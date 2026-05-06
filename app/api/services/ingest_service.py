import asyncio
from dataclasses import dataclass

import structlog
from fastapi import HTTPException, UploadFile

from app.adapters import OpenAIEmbedder, WeaviateStore
from app.ingest import chunk_document, ingest_chunks
from app.protocols import Chunk

log = structlog.get_logger("compass.api.ingest")


@dataclass(frozen=True)
class FileIngestSummary:
    filename: str
    chunks: int


@dataclass(frozen=True)
class IngestResult:
    files: list[FileIngestSummary]
    chunks_indexed: int


class IngestService:
    MAX_FILES_PER_REQUEST = 20
    MAX_FILE_BYTES = 10 * 1024 * 1024

    def __init__(self, embedder: OpenAIEmbedder, vector_store: WeaviateStore) -> None:
        self._embedder = embedder
        self._vector_store = vector_store

    async def ingest(self, files: list[UploadFile]) -> IngestResult:
        self._validate_filenames(files)
        results = await asyncio.gather(*(self._read_and_chunk(f) for f in files))
        all_chunks: list[Chunk] = [c for _, fc in results for c in fc]
        indexed = await ingest_chunks(all_chunks, self._embedder, self._vector_store)
        return IngestResult(
            files=[FileIngestSummary(filename=fn, chunks=len(fc)) for fn, fc in results],
            chunks_indexed=indexed,
        )

    def _validate_filenames(self, files: list[UploadFile]) -> None:
        if not files:
            raise HTTPException(status_code=400, detail="no files uploaded")
        if len(files) > self.MAX_FILES_PER_REQUEST:
            raise HTTPException(
                status_code=400,
                detail=f"too many files (max {self.MAX_FILES_PER_REQUEST})",
            )
        for f in files:
            if not f.filename or not f.filename.lower().endswith(".md"):
                raise HTTPException(
                    status_code=400,
                    detail=f"only .md files allowed: {f.filename!r}",
                )

    async def _read_and_chunk(self, f: UploadFile) -> tuple[str, list[Chunk]]:
        raw = await f.read()
        if len(raw) > self.MAX_FILE_BYTES:
            raise HTTPException(
                status_code=400,
                detail=f"file too large: {f.filename!r} ({len(raw)} > {self.MAX_FILE_BYTES} bytes)",
            )
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"file is not valid UTF-8: {f.filename!r}",
            ) from exc
        filename = f.filename or ""
        chunks = await asyncio.to_thread(chunk_document, content, filename)
        log.info("chunked_upload", source=filename, chunks=len(chunks))
        return filename, chunks
