from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Turn:
    user: str
    assistant: str


@dataclass(frozen=True)
class SessionMemory:
    summary: str
    recent_turns: tuple[Turn, ...]


class MemoryStore(Protocol):
    async def get(self, session_id: str) -> SessionMemory: ...

    async def append_turn(self, session_id: str, turn: Turn) -> None: ...

    async def replace_summary(
        self,
        session_id: str,
        summary: str,
        kept_turns: list[Turn],
    ) -> None: ...
