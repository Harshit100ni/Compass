from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters import (
    CohereReranker,
    OpenAIChat,
    OpenAIEmbedder,
    RedisMemoryStore,
    WeaviateStore,
)
from app.agents import Answerer, Rewriter, ScopeGuard, build_retriever_graph
from app.api.routes import chat, health, upload
from app.core import configure_logging, get_settings
from app.memory import Summarizer
from app.orchestrator import build_graph

log = structlog.get_logger("compass.api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(level=settings.log_level)
    api_key = settings.openai.api_key
    agents_cfg = settings.agents

    async with AsyncExitStack() as stack:
        rewriter_llm = await stack.enter_async_context(
            OpenAIChat(api_key=api_key, model=agents_cfg.rewriter_model)
        )
        scope_guard_llm = await stack.enter_async_context(
            OpenAIChat(api_key=api_key, model=agents_cfg.scope_guard_model)
        )
        retriever_llm = await stack.enter_async_context(
            OpenAIChat(api_key=api_key, model=agents_cfg.retriever_model)
        )
        answerer_llm = await stack.enter_async_context(
            OpenAIChat(api_key=api_key, model=agents_cfg.answerer_model)
        )
        summarizer_llm = await stack.enter_async_context(
            OpenAIChat(api_key=api_key, model=agents_cfg.rewriter_model)
        )

        embedder = await stack.enter_async_context(OpenAIEmbedder(settings.openai))
        vector_store = await stack.enter_async_context(WeaviateStore(settings.weaviate))
        reranker = await stack.enter_async_context(CohereReranker(settings.cohere))
        memory_store = await stack.enter_async_context(
            RedisMemoryStore(settings.redis, settings.memory)
        )

        await vector_store.ensure_collection()

        retriever_subgraph = build_retriever_graph(
            retriever_llm,
            embedder,
            vector_store,
            reranker,
            max_iterations=settings.retriever.max_iterations,
            top_k_retrieve=settings.retriever.top_k_retrieve,
            top_k_rerank=settings.retriever.top_k_rerank,
            hybrid_alpha=settings.retriever.hybrid_alpha,
        )
        graph = build_graph(
            rewriter=Rewriter(rewriter_llm),
            scope_guard=ScopeGuard(scope_guard_llm),
            answerer=Answerer(answerer_llm),
            retriever_subgraph=retriever_subgraph,
            memory_store=memory_store,
            summarizer=Summarizer(summarizer_llm),
            buffer_threshold=settings.memory.buffer_threshold,
            overflow_batch=settings.memory.overflow_batch,
        )

        app.state.embedder = embedder
        app.state.vector_store = vector_store
        app.state.memory_store = memory_store
        app.state.graph = graph

        log.info("api_started")
        yield
        log.info("api_stopping")


app = FastAPI(title="Compass API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(upload.router)
