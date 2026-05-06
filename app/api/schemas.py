from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1)
    message: str = Field(min_length=1)


class CitationModel(BaseModel):
    source: str
    doc_title: str
    header_path: str
    section_number: str


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    citations: list[CitationModel]
    in_scope: bool


class UploadFileResult(BaseModel):
    filename: str
    chunks: int


class UploadResponse(BaseModel):
    files: list[UploadFileResult]
    chunks_indexed: int


class LivenessStatus(BaseModel):
    status: str


class ReadinessStatus(BaseModel):
    status: str
    weaviate: str
    redis: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
