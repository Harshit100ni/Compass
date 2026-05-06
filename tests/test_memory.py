from unittest.mock import AsyncMock

from app.adapters.redis_memory import decode_turn, encode_turn, session_keys
from app.memory.manager import record_turn
from app.memory.summarizer import build_summary_prompt
from app.protocols import SessionMemory, Turn


def test_session_keys_use_namespaced_format():
    assert session_keys("abc") == ("session:abc:summary", "session:abc:buffer")


def test_turn_encode_decode_roundtrip():
    turn = Turn(user="how many vacation days?", assistant="24 days per year")
    assert decode_turn(encode_turn(turn)) == turn


def test_summary_prompt_includes_existing_summary_and_new_turns():
    prompt = build_summary_prompt(
        existing_summary="Earlier discussion of leave entitlements.",
        turns=[Turn(user="q1", assistant="a1")],
    )
    assert "Earlier discussion of leave entitlements." in prompt
    assert "User: q1" in prompt
    assert "Assistant: a1" in prompt


def test_summary_prompt_handles_empty_existing_summary():
    prompt = build_summary_prompt(existing_summary="", turns=[Turn(user="q", assistant="a")])
    assert "(none yet)" in prompt


async def test_record_turn_below_threshold_does_not_summarize():
    store = AsyncMock()
    store.get.return_value = SessionMemory(
        summary="prev",
        recent_turns=tuple(Turn(f"q{i}", f"a{i}") for i in range(5)),
    )
    summarizer = AsyncMock()

    await record_turn(
        "s1",
        Turn("new_q", "new_a"),
        store,
        summarizer,
        buffer_threshold=6,
        overflow_batch=3,
    )

    store.append_turn.assert_awaited_once_with("s1", Turn("new_q", "new_a"))
    summarizer.summarize.assert_not_awaited()
    store.replace_summary.assert_not_awaited()


async def test_record_turn_exactly_at_threshold_does_not_summarize():
    store = AsyncMock()
    store.get.return_value = SessionMemory(
        summary="prev",
        recent_turns=tuple(Turn(f"q{i}", f"a{i}") for i in range(6)),
    )
    summarizer = AsyncMock()

    await record_turn(
        "s1",
        Turn("new_q", "new_a"),
        store,
        summarizer,
        buffer_threshold=6,
        overflow_batch=3,
    )

    summarizer.summarize.assert_not_awaited()
    store.replace_summary.assert_not_awaited()


async def test_record_turn_over_threshold_summarizes_oldest_and_keeps_rest():
    seven_turns = tuple(Turn(f"q{i}", f"a{i}") for i in range(7))
    store = AsyncMock()
    store.get.return_value = SessionMemory(summary="prev_summary", recent_turns=seven_turns)
    summarizer = AsyncMock()
    summarizer.summarize.return_value = "fresh summary"

    await record_turn(
        "s1",
        Turn("ignored", "ignored"),
        store,
        summarizer,
        buffer_threshold=6,
        overflow_batch=3,
    )

    summarizer.summarize.assert_awaited_once_with("prev_summary", list(seven_turns[:3]))
    store.replace_summary.assert_awaited_once_with("s1", "fresh summary", list(seven_turns[3:]))
