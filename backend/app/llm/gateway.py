"""LLM Gateway — the single seam every caller goes through.

Responsibilities:
    1. Normalize input (str | list[Message]) into a message list.
    2. Hash + check Redis for an existing response.
    3. Dispatch to the configured primary provider, retrying once on
       timeout. Fallback to a secondary provider is intentionally not
       wired yet (will slot in here later).
    4. Compute cost from the central pricing table.
    5. Log via structlog and persist a row to llm_calls.
    6. Return an LLMResponse with all bookkeeping fields.

No service code should import providers directly; everything goes
through LLMGateway.
"""

from __future__ import annotations

import time
from typing import Literal

import structlog
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.llm.cache import (
    LLMCache,
    completion_cache_key,
    embedding_cache_key,
)
from app.llm.cost import cost_cents
from app.llm.providers.base import (
    BaseLLMProvider,
    ProviderError,
    ProviderTimeoutError,
)
from app.llm.providers.types import Message

log = structlog.get_logger(__name__)

DEFAULT_CACHE_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


class LLMUnavailableError(Exception):
    """Raised when the gateway cannot produce a response after exhausting
    its retry/fallback options."""


class LLMResponse(BaseModel):
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_cents: float
    latency_ms: int
    cache_hit: bool


class LLMGateway:
    def __init__(
        self,
        *,
        primary: BaseLLMProvider,
        embedder: BaseLLMProvider,
        cache: LLMCache,
        engine: AsyncEngine | None,
        request_timeout_seconds: float = 30.0,
        default_cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
    ) -> None:
        self._primary = primary
        self._embedder = embedder
        self._cache = cache
        self._engine = engine
        self._timeout = request_timeout_seconds
        self._default_ttl = default_cache_ttl_seconds

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def complete(
        self,
        prompt: str | list[Message],
        *,
        cache_key: str | None = None,
        ttl_seconds: int | None = None,
        model: str = "claude-sonnet-4-6",
        max_tokens: int = 1000,
        temperature: float = 0.2,
        response_format: Literal["text", "json"] = "text",
        user_id: str | None = None,
    ) -> LLMResponse:
        messages = self._normalize_prompt(prompt)
        key = completion_cache_key(
            messages,
            model=model,
            temperature=temperature,
            response_format=response_format,
            extra_key=cache_key,
        )

        started = time.perf_counter()

        cached = await self._cache.get(key)
        if cached is not None:
            latency_ms = int((time.perf_counter() - started) * 1000)
            response = LLMResponse(
                content=cached["content"],
                model=cached["model"],
                prompt_tokens=cached["prompt_tokens"],
                completion_tokens=cached["completion_tokens"],
                cost_cents=0.0,  # cached calls are free
                latency_ms=latency_ms,
                cache_hit=True,
            )
            await self._record(
                response,
                provider=self._primary.name,
                prompt_hash=key,
                user_id=user_id,
            )
            return response

        result = await self._call_with_retry(
            messages=messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            response_format=response_format,
        )

        latency_ms = int((time.perf_counter() - started) * 1000)
        cost = cost_cents(result.model, result.prompt_tokens, result.completion_tokens)

        response = LLMResponse(
            content=result.content,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            cost_cents=cost,
            latency_ms=latency_ms,
            cache_hit=False,
        )

        await self._cache.set(
            key,
            {
                "content": response.content,
                "model": response.model,
                "prompt_tokens": response.prompt_tokens,
                "completion_tokens": response.completion_tokens,
            },
            ttl_seconds=ttl_seconds if ttl_seconds is not None else self._default_ttl,
        )
        await self._record(
            response,
            provider=self._primary.name,
            prompt_hash=key,
            user_id=user_id,
        )
        return response

    async def embed(
        self,
        texts: list[str],
        model: str = "text-embedding-3-small",
    ) -> list[list[float]]:
        # Per-text caching so a partial overlap with prior calls still benefits.
        results: list[list[float] | None] = [None] * len(texts)
        misses: list[tuple[int, str]] = []

        for i, txt in enumerate(texts):
            key = embedding_cache_key(txt, model=model)
            cached = await self._cache.get(key)
            if cached is not None:
                results[i] = cached
            else:
                misses.append((i, txt))

        if misses:
            miss_texts = [t for _, t in misses]
            try:
                vectors = await self._embedder.embed(
                    miss_texts, model=model, timeout=self._timeout
                )
            except ProviderError as exc:
                log.error("llm.embed.failed", model=model, error=str(exc))
                raise LLMUnavailableError(f"embedding failed: {exc}") from exc

            for (i, txt), vec in zip(misses, vectors, strict=True):
                results[i] = vec
                await self._cache.set(
                    embedding_cache_key(txt, model=model),
                    vec,
                    ttl_seconds=None,  # embeddings are deterministic; cache forever.
                )

        # All slots are filled at this point.
        return [r for r in results if r is not None]

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_prompt(prompt: str | list[Message]) -> list[Message]:
        if isinstance(prompt, str):
            return [{"role": "user", "content": prompt}]
        return prompt

    async def _call_with_retry(
        self,
        *,
        messages: list[Message],
        model: str,
        max_tokens: int,
        temperature: float,
        response_format: Literal["text", "json"],
    ):
        # Spec: timeout -> retry once -> raise. Fallback provider will
        # slot in here once configured.
        attempts = 0
        last_exc: Exception | None = None
        while attempts < 2:
            attempts += 1
            try:
                return await self._primary.complete(
                    messages,
                    model=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    response_format=response_format,
                    timeout=self._timeout,
                )
            except ProviderTimeoutError as exc:
                last_exc = exc
                log.warning(
                    "llm.complete.timeout",
                    provider=self._primary.name,
                    model=model,
                    attempt=attempts,
                )
                continue
            except ProviderError as exc:
                log.error(
                    "llm.complete.provider_error",
                    provider=self._primary.name,
                    model=model,
                    error=str(exc),
                )
                raise LLMUnavailableError(str(exc)) from exc

        raise LLMUnavailableError(
            f"primary provider {self._primary.name} timed out after {attempts} attempts"
        ) from last_exc

    async def _record(
        self,
        response: LLMResponse,
        *,
        provider: str,
        prompt_hash: str,
        user_id: str | None,
    ) -> None:
        log.info(
            "llm.call",
            provider=provider,
            model=response.model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            cost_cents=response.cost_cents,
            latency_ms=response.latency_ms,
            cache_hit=response.cache_hit,
            user_id=user_id,
        )

        if self._engine is None:
            return

        async with self._engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO llm_calls (
                        user_id, prompt_hash, model, provider,
                        prompt_tokens, completion_tokens,
                        cost_cents, latency_ms, cache_hit
                    ) VALUES (
                        :user_id, :prompt_hash, :model, :provider,
                        :prompt_tokens, :completion_tokens,
                        :cost_cents, :latency_ms, :cache_hit
                    )
                    """
                ),
                {
                    "user_id": user_id,
                    "prompt_hash": prompt_hash,
                    "model": response.model,
                    "provider": provider,
                    "prompt_tokens": response.prompt_tokens,
                    "completion_tokens": response.completion_tokens,
                    "cost_cents": response.cost_cents,
                    "latency_ms": response.latency_ms,
                    "cache_hit": response.cache_hit,
                },
            )
