"""Redis-backed cache for completions and embeddings.

Cache keys:
    llm:completion:<sha256(prompt|model|temperature|response_format)>
    llm:embedding:<sha256(text|model)>

Completions honor a per-call TTL (default 7 days). Embeddings are
deterministic for a (model, text) pair, so we cache them with no TTL.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from app.llm.providers.types import Message

if TYPE_CHECKING:
    from redis.asyncio import Redis

COMPLETION_PREFIX = "llm:completion:"
EMBEDDING_PREFIX = "llm:embedding:"


def _digest(parts: list[Any]) -> str:
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def completion_cache_key(
    messages: list[Message],
    *,
    model: str,
    temperature: float,
    response_format: str,
    extra_key: str | None = None,
) -> str:
    """Stable key for a completion request. `extra_key` lets callers
    namespace by arbitrary context (e.g. tenant id) when prompts alone
    don't fully identify the request."""
    return COMPLETION_PREFIX + _digest(
        [messages, model, temperature, response_format, extra_key]
    )


def embedding_cache_key(text: str, *, model: str) -> str:
    return EMBEDDING_PREFIX + _digest([text, model])


class LLMCache:
    """Thin async wrapper around redis. Stores JSON-serialized payloads."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def get(self, key: str) -> Any | None:
        raw = await self._redis.get(key)
        if raw is None:
            return None
        return json.loads(raw)

    async def set(self, key: str, value: Any, *, ttl_seconds: int | None) -> None:
        payload = json.dumps(value, separators=(",", ":"))
        if ttl_seconds is None:
            await self._redis.set(key, payload)
        else:
            await self._redis.set(key, payload, ex=ttl_seconds)
