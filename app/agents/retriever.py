import json
from typing import TypedDict

import structlog
from langgraph.graph import END, START, StateGraph

from app.agents.prompts import RETRIEVER_PERSONA
from app.protocols import LLM, Embedder, Message, Reranker, RetrievedChunk, VectorStore

log = structlog.get_logger("compass.retriever")


class RetrieverState(TypedDict):
    query: str
    iteration: int
    tools_called: list[str]
    pending_search: str
    next_action: str
    candidates: list[RetrievedChunk]
    final: list[RetrievedChunk]
    history: list[str]


def _format_candidates_summary(candidates: list[RetrievedChunk]) -> str:
    if not candidates:
        return "(none)"
    lines = []
    for i, retrieved in enumerate(candidates[:10], start=1):
        c = retrieved.chunk
        section = f"§{c.section_number}" if c.section_number else "(top)"
        header = c.header_path or "(top)"
        lines.append(f"  {i}. {c.source} > {header} {section} score={retrieved.score:.3f}")
    return "\n".join(lines)


def route_from_agent(state: RetrieverState) -> str:
    action = state.get("next_action", "")
    if action == "hybrid_search":
        return "hybrid_search"
    if action == "rerank":
        return "rerank"
    return "finalize"


def route_after_tool(state: RetrieverState, max_iterations: int) -> str:
    if state["iteration"] >= max_iterations:
        return "finalize"
    return "agent"


def initial_state(query: str) -> RetrieverState:
    return RetrieverState(
        query=query,
        iteration=0,
        tools_called=[],
        pending_search="",
        next_action="",
        candidates=[],
        final=[],
        history=[],
    )


def build_retriever_graph(
    llm: LLM,
    embedder: Embedder,
    vector_store: VectorStore,
    reranker: Reranker,
    *,
    max_iterations: int,
    top_k_retrieve: int,
    top_k_rerank: int,
    hybrid_alpha: float,
):
    async def agent_node(state: RetrieverState) -> dict:
        history_text = "\n".join(state["history"]) if state["history"] else "(no actions yet)"
        candidates_text = _format_candidates_summary(state["candidates"])
        user_prompt = (
            f"User query: {state['query']}\n\n"
            f"Actions so far:\n{history_text}\n\n"
            f"Latest candidates:\n{candidates_text}\n\n"
            f"Iteration {state['iteration'] + 1} of {max_iterations}. Choose next action."
        )
        response = await llm.complete(
            messages=[
                Message(role="system", content=RETRIEVER_PERSONA),
                Message(role="user", content=user_prompt),
            ],
            temperature=0.0,
            json_mode=True,
        )
        action_data = json.loads(response)
        action = action_data.get("action", "done")
        return {
            "next_action": action,
            "pending_search": action_data.get("query", ""),
        }

    async def hybrid_search_node(state: RetrieverState) -> dict:
        search_query = state["pending_search"] or state["query"]
        [vector] = await embedder.embed([search_query])
        candidates = await vector_store.hybrid_search(
            query=search_query,
            query_vector=vector,
            limit=top_k_retrieve,
            alpha=hybrid_alpha,
        )
        log.info("hybrid_search", query=search_query, results=len(candidates))
        return {
            "candidates": candidates,
            "iteration": state["iteration"] + 1,
            "tools_called": state["tools_called"] + ["hybrid_search"],
            "history": state["history"]
            + [f"hybrid_search({search_query!r}) → {len(candidates)} candidates"],
        }

    async def rerank_node(state: RetrieverState) -> dict:
        if not state["candidates"]:
            return {
                "iteration": state["iteration"] + 1,
                "tools_called": state["tools_called"] + ["rerank"],
                "history": state["history"] + ["rerank() → no candidates to rerank"],
            }
        reranked = await reranker.rerank(state["query"], state["candidates"], top_k_rerank)
        log.info("rerank", results=len(reranked))
        return {
            "final": reranked,
            "iteration": state["iteration"] + 1,
            "tools_called": state["tools_called"] + ["rerank"],
            "history": state["history"] + [f"rerank() → top {len(reranked)}"],
        }

    async def finalize_node(state: RetrieverState) -> dict:
        if not state["candidates"]:
            return {"final": []}
        reranked = await reranker.rerank(state["query"], state["candidates"], top_k_rerank)
        log.info("finalize_rerank", results=len(reranked))
        return {"final": reranked}

    graph = StateGraph(RetrieverState)
    graph.add_node("agent", agent_node)
    graph.add_node("hybrid_search", hybrid_search_node)
    graph.add_node("rerank", rerank_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        route_from_agent,
        {"hybrid_search": "hybrid_search", "rerank": "rerank", "finalize": "finalize"},
    )
    graph.add_conditional_edges(
        "hybrid_search",
        lambda state: route_after_tool(state, max_iterations),
        {"agent": "agent", "finalize": "finalize"},
    )
    graph.add_conditional_edges(
        "rerank",
        lambda state: route_after_tool(state, max_iterations),
        {"agent": "agent", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)

    return graph.compile()
