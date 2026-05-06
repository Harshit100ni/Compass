from app.agents.retriever.state import RetrieverState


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
