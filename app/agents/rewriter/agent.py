from app.agents.rewriter.prompt import REWRITER_PERSONA
from app.protocols import LLM, Message, Turn


def _format_history(summary: str, recent_turns: list[Turn]) -> str:
    parts = []
    if summary.strip():
        parts.append(f"Conversation summary:\n{summary.strip()}")
    if recent_turns:
        turns_text = "\n\n".join(f"User: {t.user}\nAssistant: {t.assistant}" for t in recent_turns)
        parts.append(f"Recent turns:\n{turns_text}")
    return "\n\n".join(parts) if parts else "(no prior conversation)"


class Rewriter:
    def __init__(self, llm: LLM, persona: str = REWRITER_PERSONA):
        self._llm = llm
        self._persona = persona

    async def rewrite(self, query: str, summary: str, recent_turns: list[Turn]) -> str:
        user_prompt = (
            f"{_format_history(summary, recent_turns)}\n\n"
            f"Latest user message:\n{query}\n\n"
            f"Rewritten standalone query:"
        )
        return await self._llm.complete(
            messages=[
                Message(role="system", content=self._persona),
                Message(role="user", content=user_prompt),
            ],
            temperature=0.0,
        )
