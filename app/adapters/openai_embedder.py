import asyncio

from openai import AsyncOpenAI

from app.core import OpenAIConfig

EMBED_BATCH_SIZE = 100
EMBED_CONCURRENCY = 5


class OpenAIEmbedder:
    def __init__(self, config: OpenAIConfig):
        self._client = AsyncOpenAI(api_key=config.api_key.get_secret_value())
        self._model = config.embedding_model
        self._semaphore = asyncio.Semaphore(EMBED_CONCURRENCY)

    async def __aenter__(self) -> "OpenAIEmbedder":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self._client.close()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        batches = [
            texts[start : start + EMBED_BATCH_SIZE]
            for start in range(0, len(texts), EMBED_BATCH_SIZE)
        ]
        results = await asyncio.gather(*(self._embed_batch(batch) for batch in batches))
        return [embedding for batch in results for embedding in batch]

    async def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        async with self._semaphore:
            response = await self._client.embeddings.create(model=self._model, input=batch)
        return [item.embedding for item in response.data]
