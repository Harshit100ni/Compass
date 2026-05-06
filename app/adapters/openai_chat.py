from openai import AsyncOpenAI
from pydantic import SecretStr

from app.protocols import Message


class OpenAIChat:
    def __init__(self, api_key: SecretStr, model: str):
        self._client = AsyncOpenAI(api_key=api_key.get_secret_value())
        self._model = model

    async def __aenter__(self) -> "OpenAIChat":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self._client.close()

    async def complete(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> str:
        kwargs = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = await self._client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""
