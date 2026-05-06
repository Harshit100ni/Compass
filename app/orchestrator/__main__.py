import asyncio
import uuid

import structlog

from app.adapters import (
    CohereReranker,
    OpenAIChat,
    OpenAIEmbedder,
    RedisMemoryStore,
    WeaviateStore,
)
from app.agents import Answerer, Rewriter, ScopeGuard, build_retriever_graph
from app.core import configure_logging, get_settings
from app.memory import Summarizer
from app.orchestrator import build_graph, initial_turn_state

log = structlog.get_logger("compass.orchestrator.smoke")

SMOKE_MESSAGES = [
    "How many vacation days do I get per year?",
    "Can I carry them forward to next year?",
    "What's the weather in Tokyo today?",
]


async def main() -> None:
    configure_logging()
    settings = get_settings()
    agents_cfg = settings.agents
    api_key = settings.openai.api_key

    rewriter_llm = OpenAIChat(api_key=api_key, model=agents_cfg.rewriter_model)
    scope_guard_llm = OpenAIChat(api_key=api_key, model=agents_cfg.scope_guard_model)
    retriever_llm = OpenAIChat(api_key=api_key, model=agents_cfg.retriever_model)
    answerer_llm = OpenAIChat(api_key=api_key, model=agents_cfg.answerer_model)
    summarizer_llm = OpenAIChat(api_key=api_key, model=agents_cfg.rewriter_model)

    async with (
        OpenAIEmbedder(settings.openai) as embedder,
        WeaviateStore(settings.weaviate) as vector_store,
        CohereReranker(settings.cohere) as reranker,
        RedisMemoryStore(settings.redis, settings.memory) as memory_store,
        rewriter_llm,
        scope_guard_llm,
        retriever_llm,
        answerer_llm,
        summarizer_llm,
    ):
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

        session_id = f"smoke-{uuid.uuid4()}"
        log.info("smoke_start", session_id=session_id)

        for message in SMOKE_MESSAGES:
            log.info("user_turn", message=message)
            result = await graph.ainvoke(initial_turn_state(session_id, message))
            log.info(
                "assistant_turn",
                in_scope=result["in_scope"],
                citations=len(result["citations"]),
                answer=result["answer"],
            )


if __name__ == "__main__":
    asyncio.run(main())
