from app.agents.retriever import RetrieverState, initial_state, route_after_tool, route_from_agent


def _state(**overrides) -> RetrieverState:
    base = initial_state("any query")
    base.update(overrides)
    return base


def test_route_from_agent_hybrid_search():
    assert route_from_agent(_state(next_action="hybrid_search")) == "hybrid_search"


def test_route_from_agent_rerank():
    assert route_from_agent(_state(next_action="rerank")) == "rerank"


def test_route_from_agent_done_routes_to_finalize():
    assert route_from_agent(_state(next_action="done")) == "finalize"


def test_route_from_agent_unknown_action_routes_to_finalize():
    assert route_from_agent(_state(next_action="totally_made_up")) == "finalize"


def test_route_from_agent_empty_action_routes_to_finalize():
    assert route_from_agent(_state(next_action="")) == "finalize"


def test_route_after_tool_under_cap_continues_to_agent():
    assert route_after_tool(_state(iteration=1), max_iterations=3) == "agent"


def test_route_after_tool_at_cap_routes_to_finalize():
    assert route_after_tool(_state(iteration=3), max_iterations=3) == "finalize"


def test_route_after_tool_over_cap_routes_to_finalize():
    assert route_after_tool(_state(iteration=5), max_iterations=3) == "finalize"
