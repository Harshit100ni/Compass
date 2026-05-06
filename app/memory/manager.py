import structlog

from app.memory.summarizer import Summarizer
from app.protocols import MemoryStore, Turn

log = structlog.get_logger("compass.memory")


async def record_turn(
    session_id: str,
    turn: Turn,
    store: MemoryStore,
    summarizer: Summarizer,
    *,
    buffer_threshold: int,
    overflow_batch: int,
) -> None:
    """Append a turn; if buffer overflows, fold the oldest turns into the rolling summary.

    The summary is regenerated incrementally — the existing summary plus the
    overflow turns become the new summary. The most recent turns stay verbatim.
    """
    await store.append_turn(session_id, turn)
    memory = await store.get(session_id)

    if len(memory.recent_turns) <= buffer_threshold:
        return

    oldest = list(memory.recent_turns[:overflow_batch])
    kept = list(memory.recent_turns[overflow_batch:])
    new_summary = await summarizer.summarize(memory.summary, oldest)
    await store.replace_summary(session_id, new_summary, kept)
    log.info(
        "summarized_overflow",
        session_id=session_id,
        summarized_turns=len(oldest),
        kept_turns=len(kept),
    )
