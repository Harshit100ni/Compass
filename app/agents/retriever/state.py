from typing import TypedDict

from app.protocols import RetrievedChunk


class RetrieverState(TypedDict):
    query: str
    iteration: int
    tools_called: list[str]
    pending_search: str
    next_action: str
    candidates: list[RetrievedChunk]
    final: list[RetrievedChunk]
    history: list[str]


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
