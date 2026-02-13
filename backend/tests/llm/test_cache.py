from __future__ import annotations

from app.llm.cache import (
    LLMCache,
    completion_cache_key,
    embedding_cache_key,
)
from app.llm.providers.types import Message


def _msg(role: str, content: str) -> Message:
    return {"role": role, "content": content}  # type: ignore[typeddict-item]


def test_completion_key_is_stable_across_equivalent_inputs() -> None:
    msgs = [_msg("user", "hi")]
    a = completion_cache_key(msgs, model="m", temperature=0.2, response_format="text")
    b = completion_cache_key(msgs, model="m", temperature=0.2, response_format="text")
    assert a == b


def test_completion_key_changes_when_temperature_changes() -> None:
    msgs = [_msg("user", "hi")]
    a = completion_cache_key(msgs, model="m", temperature=0.2, response_format="text")
    b = completion_cache_key(msgs, model="m", temperature=0.7, response_format="text")
    assert a != b


def test_completion_key_changes_when_extra_key_changes() -> None:
    msgs = [_msg("user", "hi")]
    a = completion_cache_key(
        msgs, model="m", temperature=0.2, response_format="text", extra_key="tenant-a"
    )
    b = completion_cache_key(
        msgs, model="m", temperature=0.2, response_format="text", extra_key="tenant-b"
    )
    assert a != b


def test_embedding_key_changes_with_text_and_model() -> None:
    assert embedding_cache_key("a", model="m1") != embedding_cache_key("b", model="m1")
    assert embedding_cache_key("a", model="m1") != embedding_cache_key("a", model="m2")


async def test_set_and_get_roundtrip(cache: LLMCache) -> None:
    await cache.set("k", {"hello": "world"}, ttl_seconds=60)
    assert await cache.get("k") == {"hello": "world"}


async def test_get_missing_returns_none(cache: LLMCache) -> None:
    assert await cache.get("nope") is None


async def test_set_with_no_ttl_persists(cache: LLMCache, redis_client) -> None:
    await cache.set("forever", [1, 2, 3], ttl_seconds=None)
    assert await cache.get("forever") == [1, 2, 3]
    # No TTL set means redis returns -1 for the key.
    assert await redis_client.ttl("forever") == -1
