import cohere

from app.core import CohereConfig
from app.protocols import RetrievedChunk

DEFAULT_MODEL = "rerank-english-v3.0"


class CohereReranker:
    def __init__(self, config: CohereConfig, model: str = DEFAULT_MODEL):
        self._client = cohere.AsyncClientV2(api_key=config.api_key.get_secret_value())
        self._model = model

    async def __aenter__(self) -> "CohereReranker":
        await self._client.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self._client.__aexit__(exc_type, exc_val, exc_tb)

    async def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int,
    ) -> list[RetrievedChunk]:
        documents = [retrieved.chunk.content for retrieved in chunks]
        response = await self._client.rerank(
            model=self._model,
            query=query,
            documents=documents,
            top_n=top_k,
        )
        return [
            RetrievedChunk(
                chunk=chunks[result.index].chunk,
                score=result.relevance_score,
            )
            for result in response.results
        ]
