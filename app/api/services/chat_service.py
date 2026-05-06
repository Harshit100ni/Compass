from dataclasses import dataclass
from typing import Any

from app.agents import Citation
from app.orchestrator import initial_turn_state


@dataclass(frozen=True)
class ChatResult:
    answer: str
    citations: list[Citation]
    in_scope: bool


class ChatService:
    def __init__(self, graph: Any) -> None:
        self._graph = graph

    async def chat(self, session_id: str, message: str) -> ChatResult:
        state = initial_turn_state(session_id, message)
        result = await self._graph.ainvoke(state)
        return ChatResult(
            answer=result["answer"],
            citations=result["citations"],
            in_scope=result["in_scope"],
        )
