from fastapi import APIRouter

from app.agents import Citation
from app.api.dependencies import ChatServiceDep
from app.api.schemas import ChatRequest, ChatResponse, CitationModel

router = APIRouter()


def _to_citation_model(c: Citation) -> CitationModel:
    return CitationModel(
        source=c.source,
        doc_title=c.doc_title,
        header_path=c.header_path,
        section_number=c.section_number,
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, service: ChatServiceDep) -> ChatResponse:
    result = await service.chat(request.session_id, request.message)
    return ChatResponse(
        session_id=request.session_id,
        answer=result.answer,
        citations=[_to_citation_model(c) for c in result.citations],
        in_scope=result.in_scope,
    )
