import asyncio

import structlog
from fastapi import APIRouter, HTTPException, UploadFile

from app.api.dependencies import EmbedderDep, VectorStoreDep
from app.api.schemas import UploadFileResult, UploadResponse
from app.ingest import chunk_document, ingest_chunks
from app.protocols import Chunk

log = structlog.get_logger("compass.api.upload")
router = APIRouter()

MAX_FILES_PER_REQUEST = 20
MAX_FILE_BYTES = 10 * 1024 * 1024


def _validate_filenames(files: list[UploadFile]) -> None:
    if not files:
        raise HTTPException(status_code=400, detail="no files uploaded")
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=400,
            detail=f"too many files (max {MAX_FILES_PER_REQUEST})",
        )
    for f in files:
        if not f.filename or not f.filename.lower().endswith(".md"):
            raise HTTPException(
                status_code=400,
                detail=f"only .md files allowed: {f.filename!r}",
            )


async def _read_and_chunk(f: UploadFile) -> tuple[str, list[Chunk]]:
    raw = await f.read()
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"file too large: {f.filename!r} ({len(raw)} > {MAX_FILE_BYTES} bytes)",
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


@router.post("/upload", response_model=UploadResponse)
async def upload(
    files: list[UploadFile],
    embedder: EmbedderDep,
    vector_store: VectorStoreDep,
) -> UploadResponse:
    _validate_filenames(files)
    results = await asyncio.gather(*(_read_and_chunk(f) for f in files))
    all_chunks: list[Chunk] = [c for _, file_chunks in results for c in file_chunks]
    indexed = await ingest_chunks(all_chunks, embedder, vector_store)
    return UploadResponse(
        files=[UploadFileResult(filename=fn, chunks=len(fc)) for fn, fc in results],
        chunks_indexed=indexed,
    )
