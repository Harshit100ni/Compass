import json

import redis.asyncio as redis

from app.core import MemoryConfig, RedisConfig
from app.protocols import SessionMemory, Turn


def session_keys(session_id: str) -> tuple[str, str]:
    return f"session:{session_id}:summary", f"session:{session_id}:buffer"


def encode_turn(turn: Turn) -> str:
    return json.dumps({"user": turn.user, "assistant": turn.assistant})


def decode_turn(payload: str) -> Turn:
    data = json.loads(payload)
    return Turn(user=data["user"], assistant=data["assistant"])


class RedisMemoryStore:
    def __init__(self, redis_config: RedisConfig, memory_config: MemoryConfig):
        self._client = redis.from_url(redis_config.url, decode_responses=True)
        self._ttl = memory_config.ttl_seconds

    async def __aenter__(self) -> "RedisMemoryStore":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self._client.aclose()

    async def ping(self) -> bool:
        return bool(await self._client.ping())

    async def get(self, session_id: str) -> SessionMemory:
        summary_key, buffer_key = session_keys(session_id)
        async with self._client.pipeline() as pipe:
            pipe.get(summary_key)
            pipe.lrange(buffer_key, 0, -1)
            pipe.expire(summary_key, self._ttl)
            pipe.expire(buffer_key, self._ttl)
            summary, raw_turns, _, _ = await pipe.execute()
        turns = tuple(decode_turn(payload) for payload in raw_turns)
        return SessionMemory(summary=summary or "", recent_turns=turns)

    async def append_turn(self, session_id: str, turn: Turn) -> None:
        summary_key, buffer_key = session_keys(session_id)
        async with self._client.pipeline() as pipe:
            pipe.rpush(buffer_key, encode_turn(turn))
            pipe.expire(summary_key, self._ttl)
            pipe.expire(buffer_key, self._ttl)
            await pipe.execute()

    async def replace_summary(
        self,
        session_id: str,
        summary: str,
        kept_turns: list[Turn],
    ) -> None:
        summary_key, buffer_key = session_keys(session_id)
        async with self._client.pipeline() as pipe:
            pipe.set(summary_key, summary)
            pipe.delete(buffer_key)
            if kept_turns:
                pipe.rpush(buffer_key, *(encode_turn(t) for t in kept_turns))
            pipe.expire(summary_key, self._ttl)
            pipe.expire(buffer_key, self._ttl)
            await pipe.execute()
