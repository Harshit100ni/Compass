from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Chunk:
    content: str
    source: str
    doc_title: str
    header_path: str
    section_number: str
    chunk_index: int


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...
