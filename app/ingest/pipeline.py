import asyncio
from pathlib import Path

import structlog

from app.adapters import OpenAIEmbedder, WeaviateStore
from app.core import Settings
from app.ingest.chunker import chunk_document
from app.protocols import Chunk

log = structlog.get_logger("compass.ingest")


async def ingest_chunks(
    chunks: list[Chunk],
    embedder: OpenAIEmbedder,
    store: WeaviateStore,
) -> int:
    if not chunks:
        return 0
    embeddings = await embedder.embed([chunk.content for chunk in chunks])
    log.info("embedded_chunks", total=len(chunks))
    await store.upsert(chunks, embeddings)
    log.info("upserted_chunks", total=len(chunks))
    return len(chunks)


async def ingest_documents(data_dir: Path, settings: Settings) -> int:
    files = sorted(data_dir.glob("*.md"))

    chunk_lists = await asyncio.gather(*(asyncio.to_thread(_chunk_file, f) for f in files))
    for file, document_chunks in zip(files, chunk_lists, strict=True):
        log.info("chunked_document", source=file.name, chunks=len(document_chunks))
    chunks: list[Chunk] = [chunk for sublist in chunk_lists for chunk in sublist]

    async with (
        OpenAIEmbedder(settings.openai) as embedder,
        WeaviateStore(settings.weaviate) as store,
    ):
        await store.ensure_collection()
        return await ingest_chunks(chunks, embedder, store)


def _chunk_file(file: Path) -> list[Chunk]:
    return chunk_document(file.read_text(encoding="utf-8"), source=file.name)
