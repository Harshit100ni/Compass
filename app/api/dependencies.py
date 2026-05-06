from typing import Annotated, Any

from fastapi import Depends, Request

from app.adapters import OpenAIEmbedder, RedisMemoryStore, WeaviateStore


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
