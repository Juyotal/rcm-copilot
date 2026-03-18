"""FastAPI dependency factories for service wiring.

We assemble each long-lived collaborator (Redis, LLMCache, providers,
LLMGateway, HybridRetriever) once and cache the result at module scope.
Tests override these via `app.dependency_overrides` so nothing here ever
needs a live Redis or Postgres.

Kept deliberately minimal — when auth lands (component #5), the
per-request user context will come from a separate `get_current_user`
dependency rather than being threaded through these factories.
"""

from __future__ import annotations

from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import settings
from app.db.engine import get_engine
from app.llm.cache import LLMCache
from app.llm.gateway import LLMGateway
from app.llm.providers.anthropic import AnthropicProvider
from app.llm.providers.base import BaseLLMProvider
from app.llm.providers.openai import OpenAIProvider
from app.llm.retrievers.hybrid_retriever import HybridRetriever
from app.services.denial_service import DenialService


@lru_cache(maxsize=1)
def get_redis() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)


@lru_cache(maxsize=1)
def get_cache() -> LLMCache:
    return LLMCache(get_redis())


@lru_cache(maxsize=1)
def get_primary_provider() -> BaseLLMProvider:
    if settings.llm_primary_provider == "openai":
        return OpenAIProvider(api_key=settings.openai_api_key)
    return AnthropicProvider(api_key=settings.anthropic_api_key)


@lru_cache(maxsize=1)
def get_embedder() -> BaseLLMProvider:
    # OpenAI is the embedder regardless of which provider answers completions
    # (Anthropic has no first-party embeddings API yet).
    return OpenAIProvider(api_key=settings.openai_api_key)


@lru_cache(maxsize=1)
def get_gateway() -> LLMGateway:
    return LLMGateway(
        primary=get_primary_provider(),
        embedder=get_embedder(),
        cache=get_cache(),
        engine=get_engine(),
        request_timeout_seconds=settings.llm_request_timeout_seconds,
        default_cache_ttl_seconds=settings.llm_cache_default_ttl_seconds,
    )


@lru_cache(maxsize=1)
def get_retriever() -> HybridRetriever:
    return HybridRetriever(get_gateway(), get_engine())


def get_denial_service() -> DenialService:
    # Not cached: cheap to instantiate, and keeping it per-request makes
    # dependency overrides in tests trivially scoped.
    return DenialService(retriever=get_retriever(), gateway=get_gateway())
