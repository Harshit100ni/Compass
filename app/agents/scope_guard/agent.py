from app.agents.scope_guard.prompt import SCOPE_GUARD_PERSONA
from app.protocols import LLM, Message


class ScopeGuard:
    def __init__(self, llm: LLM, persona: str = SCOPE_GUARD_PERSONA):
        self._llm = llm
        self._persona = persona

    async def is_in_scope(self, query: str) -> bool:
        response = await self._llm.complete(
            messages=[
                Message(role="system", content=self._persona),
                Message(role="user", content=query),
            ],
            temperature=0.0,
        )
        return response.strip().lower().startswith("yes")
