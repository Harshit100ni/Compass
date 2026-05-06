from app.orchestrator import initial_turn_state, route_after_scope_guard


def test_route_after_scope_guard_in_scope_goes_to_retriever():
    state = initial_turn_state("session-a", "How many vacation days?")
    state["in_scope"] = True
    assert route_after_scope_guard(state) == "retriever"


def test_route_after_scope_guard_out_of_scope_goes_to_refusal():
    state = initial_turn_state("session-a", "What's the weather?")
    state["in_scope"] = False
    assert route_after_scope_guard(state) == "refusal"


def test_initial_turn_state_defaults():
    state = initial_turn_state("session-x", "hello")
    assert state["session_id"] == "session-x"
    assert state["user_message"] == "hello"
    assert state["summary"] == ""
    assert state["recent_turns"] == []
    assert state["rewritten_query"] == ""
    assert state["in_scope"] is False
    assert state["retrieved"] == []
    assert state["answer"] == ""
    assert state["citations"] == []
