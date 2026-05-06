from app.orchestrator.state import TurnState


def route_after_scope_guard(state: TurnState) -> str:
    return "retriever" if state["in_scope"] else "refusal"
