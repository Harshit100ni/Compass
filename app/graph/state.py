from typing import TypedDict

from app.agents import Citation
from app.protocols import RetrievedChunk, Turn


class TurnState(TypedDict):
    session_id: str
    user_message: str
    summary: str
    recent_turns: list[Turn]
    rewritten_query: str
    in_scope: bool
    retrieved: list[RetrievedChunk]
    answer: str
    citations: list[Citation]


def initial_turn_state(session_id: str, user_message: str) -> TurnState:
    return TurnState(
        session_id=session_id,
        user_message=user_message,
        summary="",
        recent_turns=[],
        rewritten_query="",
        in_scope=False,
        retrieved=[],
        answer="",
        citations=[],
    )
