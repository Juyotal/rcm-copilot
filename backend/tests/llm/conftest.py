from __future__ import annotations

from collections.abc import AsyncIterator

import pytest_asyncio
from fakeredis.aioredis import FakeRedis

from app.llm.cache import LLMCache


@pytest_asyncio.fixture
async def redis_client() -> AsyncIterator[FakeRedis]:
    client = FakeRedis()
    try:
        yield client
    finally:
        await client.aclose()


@pytest_asyncio.fixture
async def cache(redis_client: FakeRedis) -> LLMCache:
    return LLMCache(redis_client)
