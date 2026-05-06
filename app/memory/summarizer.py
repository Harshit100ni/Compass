from openai import AsyncOpenAI

from app.core import OpenAIConfig
from app.protocols import Turn

_SYSTEM_PROMPT = (
    "You are summarizing an HR policy navigator conversation between a user "
    "and an assistant. Produce a concise factual summary that preserves the "
    "user's questions and the policies discussed. Drop conversational filler. "
    "Keep it to 3-5 sentences. Preserve specific policy names, section "
    "numbers, and figures the user asked about."
)


def _format_turns(turns: list[Turn]) -> str:
    return "\n\n".join(f"User: {t.user}\nAssistant: {t.assistant}" for t in turns)


def build_summary_prompt(existing_summary: str, turns: list[Turn]) -> str:
    summary_block = existing_summary.strip() or "(none yet)"
    return (
        f"Existing summary:\n{summary_block}\n\n"
        f"New turns to incorporate:\n{_format_turns(turns)}\n\n"
        "Produce an updated summary covering the entire conversation so far."
    )


class Summarizer:
    def __init__(self, config: OpenAIConfig):
        self._client = AsyncOpenAI(api_key=config.api_key.get_secret_value())
        self._model = config.chat_model

    async def __aenter__(self) -> "Summarizer":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self._client.close()

    async def summarize(self, existing_summary: str, turns: list[Turn]) -> str:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": build_summary_prompt(existing_summary, turns)},
            ],
            temperature=0.3,
        )
        return response.choices[0].message.content or ""
