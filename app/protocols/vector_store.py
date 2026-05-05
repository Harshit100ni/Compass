from dataclasses import dataclass
from typing import Protocol

from app.protocols.embedder import Chunk


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float


class VectorStore(Protocol):
    async def hybrid_search(
        self,
        query: str,
        query_vector: list[float],
        limit: int,
        alpha: float,
    ) -> list[RetrievedChunk]: ...
