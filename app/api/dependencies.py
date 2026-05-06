from typing import Annotated, Any

from fastapi import Depends, Request

from app.adapters import OpenAIEmbedder, RedisMemoryStore, WeaviateStore
from app.api.services import ChatService, IngestService


def get_graph(request: Request) -> Any:
    return request.app.state.graph


def get_embedder(request: Request) -> OpenAIEmbedder:
    return request.app.state.embedder


def get_vector_store(request: Request) -> WeaviateStore:
    return request.app.state.vector_store


def get_memory_store(request: Request) -> RedisMemoryStore:
    return request.app.state.memory_store


GraphDep = Annotated[Any, Depends(get_graph)]
EmbedderDep = Annotated[OpenAIEmbedder, Depends(get_embedder)]
VectorStoreDep = Annotated[WeaviateStore, Depends(get_vector_store)]
MemoryStoreDep = Annotated[RedisMemoryStore, Depends(get_memory_store)]


def get_chat_service(graph: GraphDep) -> ChatService:
    return ChatService(graph)


def get_ingest_service(embedder: EmbedderDep, vector_store: VectorStoreDep) -> IngestService:
    return IngestService(embedder, vector_store)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
IngestServiceDep = Annotated[IngestService, Depends(get_ingest_service)]
