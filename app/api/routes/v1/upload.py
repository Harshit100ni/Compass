from fastapi import APIRouter, UploadFile

from app.api.dependencies import IngestServiceDep
from app.api.schemas import UploadFileResult, UploadResponse

router = APIRouter()


@router.post("/upload", response_model=UploadResponse)
async def upload(files: list[UploadFile], service: IngestServiceDep) -> UploadResponse:
    result = await service.ingest(files)
    return UploadResponse(
        files=[UploadFileResult(filename=f.filename, chunks=f.chunks) for f in result.files],
        chunks_indexed=result.chunks_indexed,
    )
