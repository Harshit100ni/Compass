import structlog
from langgraph.graph import END, START, StateGraph

from app.agents import Answerer, Rewriter, ScopeGuard
from app.agents.retriever import initial_state as retriever_initial_state
from app.memory import Summarizer, record_turn
from app.orchestrator.refusal import REFUSAL_MESSAGE
from app.orchestrator.routing import route_after_scope_guard
from app.orchestrator.state import TurnState
from app.protocols import MemoryStore, Turn

log = structlog.get_logger("compass.orchestrator")


def build_graph(
    *,
    rewriter: Rewriter,
    scope_guard: ScopeGuard,
    answerer: Answerer,
    retriever_subgraph,
    memory_store: MemoryStore,
    summarizer: Summarizer,
    buffer_threshold: int,
    overflow_batch: int,
):
    async def load_memory_node(state: TurnState) -> dict:
        memory = await memory_store.get(state["session_id"])
        return {
            "summary": memory.summary,
            "recent_turns": list(memory.recent_turns),
        }

    async def rewriter_node(state: TurnState) -> dict:
        rewritten = await rewriter.rewrite(
            query=state["user_message"],
            summary=state["summary"],
            recent_turns=state["recent_turns"],
        )
        log.info("rewritten", original=state["user_message"], rewritten=rewritten)
        return {"rewritten_query": rewritten}

    async def scope_guard_node(state: TurnState) -> dict:
        in_scope = await scope_guard.is_in_scope(state["rewritten_query"])
        log.info("scope_guard", in_scope=in_scope)
        return {"in_scope": in_scope}

    async def refusal_node(state: TurnState) -> dict:
        return {
            "answer": REFUSAL_MESSAGE,
            "citations": [],
            "retrieved": [],
        }

    async def retriever_node(state: TurnState) -> dict:
        sub_state = retriever_initial_state(state["rewritten_query"])
        result = await retriever_subgraph.ainvoke(sub_state)
        return {"retrieved": result["final"]}

    async def answerer_node(state: TurnState) -> dict:
        result = await answerer.answer(state["rewritten_query"], state["retrieved"])
        return {"answer": result.answer, "citations": result.citations}

    async def persist_turn_node(state: TurnState) -> dict:
        turn = Turn(user=state["user_message"], assistant=state["answer"])
        await record_turn(
            session_id=state["session_id"],
            turn=turn,
            store=memory_store,
            summarizer=summarizer,
            buffer_threshold=buffer_threshold,
            overflow_batch=overflow_batch,
        )
        return {}

    graph = StateGraph(TurnState)
    graph.add_node("load_memory", load_memory_node)
    graph.add_node("rewriter", rewriter_node)
    graph.add_node("scope_guard", scope_guard_node)
    graph.add_node("refusal", refusal_node)
    graph.add_node("retriever", retriever_node)
    graph.add_node("answerer", answerer_node)
    graph.add_node("persist_turn", persist_turn_node)

    graph.add_edge(START, "load_memory")
    graph.add_edge("load_memory", "rewriter")
    graph.add_edge("rewriter", "scope_guard")
    graph.add_conditional_edges(
        "scope_guard",
        route_after_scope_guard,
        {"refusal": "refusal", "retriever": "retriever"},
    )
    graph.add_edge("refusal", "persist_turn")
    graph.add_edge("retriever", "answerer")
    graph.add_edge("answerer", "persist_turn")
    graph.add_edge("persist_turn", END)

    return graph.compile()
