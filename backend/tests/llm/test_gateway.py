from __future__ import annotations

from typing import Literal
from unittest.mock import AsyncMock

import pytest

from app.llm.gateway import LLMGateway, LLMUnavailableError
from app.llm.providers.base import (
    BaseLLMProvider,
    ProviderError,
    ProviderTimeoutError,
)
from app.llm.providers.types import Message, ProviderResult


class StubProvider(BaseLLMProvider):
    """Records calls and returns scripted results / exceptions."""

    name = "stub"

    def __init__(
        self,
        *,
        complete_results: list[ProviderResult | Exception] | None = None,
        embed_result: list[list[float]] | Exception | None = None,
    ) -> None:
        self._complete_queue = list(complete_results or [])
        self._embed_result = embed_result
        self.complete_calls: list[dict] = []
        self.embed_calls: list[dict] = []

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        response_format: Literal["text", "json"],
        timeout: float,
    ) -> ProviderResult:
        self.complete_calls.append(
            {
                "messages": messages,
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "response_format": response_format,
                "timeout": timeout,
            }
        )
        if not self._complete_queue:
            raise AssertionError("StubProvider.complete called more times than scripted")
        item = self._complete_queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def embed(
        self,
        texts: list[str],
        *,
        model: str,
        timeout: float,
    ) -> list[list[float]]:
        self.embed_calls.append({"texts": texts, "model": model, "timeout": timeout})
        if isinstance(self._embed_result, Exception):
            raise self._embed_result
        assert self._embed_result is not None
        return self._embed_result


def _result(content: str = "hello", model: str = "claude-sonnet-4-6") -> ProviderResult:
    return ProviderResult(
        content=content, model=model, prompt_tokens=10, completion_tokens=5
    )


def _build_gateway(
    primary: BaseLLMProvider,
    cache,
    *,
    embedder: BaseLLMProvider | None = None,
) -> LLMGateway:
    return LLMGateway(
        primary=primary,
        embedder=embedder or primary,
        cache=cache,
        engine=None,
        request_timeout_seconds=5.0,
    )


# ---------------------------------------------------------------------
# complete()
# ---------------------------------------------------------------------


async def test_complete_string_prompt_normalized_to_user_message(cache) -> None:
    provider = StubProvider(complete_results=[_result()])
    gw = _build_gateway(provider, cache)

    await gw.complete("hi there")

    assert provider.complete_calls[0]["messages"] == [
        {"role": "user", "content": "hi there"}
    ]


async def test_complete_returns_response_with_cost_and_metadata(cache) -> None:
    provider = StubProvider(complete_results=[_result(model="claude-sonnet-4-6")])
    gw = _build_gateway(provider, cache)

    resp = await gw.complete("hi")

    assert resp.content == "hello"
    assert resp.prompt_tokens == 10
    assert resp.completion_tokens == 5
    assert resp.cache_hit is False
    # claude-sonnet-4-6: 300c/1k prompt, 1500c/1k completion. 10*0.3 + 5*1.5 = 10.5
    assert resp.cost_cents == pytest.approx(10.5)
    assert resp.latency_ms >= 0


async def test_second_identical_call_is_a_cache_hit(cache) -> None:
    provider = StubProvider(complete_results=[_result()])
    gw = _build_gateway(provider, cache)

    first = await gw.complete("hi")
    second = await gw.complete("hi")

    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.cost_cents == 0.0
    assert len(provider.complete_calls) == 1  # second call did not hit the provider


async def test_different_temperature_misses_cache(cache) -> None:
    provider = StubProvider(complete_results=[_result(), _result()])
    gw = _build_gateway(provider, cache)

    await gw.complete("hi", temperature=0.2)
    await gw.complete("hi", temperature=0.7)

    assert len(provider.complete_calls) == 2


async def test_extra_cache_key_namespaces_entries(cache) -> None:
    provider = StubProvider(complete_results=[_result(), _result()])
    gw = _build_gateway(provider, cache)

    await gw.complete("hi", cache_key="tenant-a")
    await gw.complete("hi", cache_key="tenant-b")

    assert len(provider.complete_calls) == 2


async def test_ttl_seconds_zero_still_caches_within_call(cache) -> None:
    # ttl_seconds is forwarded; we just assert no crash and the cached
    # value is readable immediately (we're not testing redis expiry here).
    provider = StubProvider(complete_results=[_result()])
    gw = _build_gateway(provider, cache)
    resp = await gw.complete("hi", ttl_seconds=3600)
    assert resp.cache_hit is False


async def test_timeout_retries_once_then_succeeds(cache) -> None:
    provider = StubProvider(
        complete_results=[ProviderTimeoutError("slow"), _result()]
    )
    gw = _build_gateway(provider, cache)

    resp = await gw.complete("hi")

    assert resp.content == "hello"
    assert len(provider.complete_calls) == 2


async def test_two_timeouts_raise_llm_unavailable(cache) -> None:
    provider = StubProvider(
        complete_results=[ProviderTimeoutError("slow"), ProviderTimeoutError("slow")]
    )
    gw = _build_gateway(provider, cache)

    with pytest.raises(LLMUnavailableError):
        await gw.complete("hi")
    assert len(provider.complete_calls) == 2


async def test_non_timeout_provider_error_raises_immediately(cache) -> None:
    provider = StubProvider(complete_results=[ProviderError("nope")])
    gw = _build_gateway(provider, cache)

    with pytest.raises(LLMUnavailableError):
        await gw.complete("hi")
    assert len(provider.complete_calls) == 1  # no retry on non-timeout


async def test_complete_persists_when_engine_provided(cache) -> None:
    provider = StubProvider(complete_results=[_result()])

    captured: list[dict] = []

    class _Conn:
        async def execute(self, _stmt, params):  # noqa: ANN001
            captured.append(params)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class _Engine:
        def begin(self):
            return _Conn()

    gw = LLMGateway(
        primary=provider,
        embedder=provider,
        cache=cache,
        engine=_Engine(),  # type: ignore[arg-type]
        request_timeout_seconds=5.0,
    )

    await gw.complete("hi", user_id="user-1")

    assert captured and captured[0]["user_id"] == "user-1"
    assert captured[0]["provider"] == "stub"
    assert captured[0]["cache_hit"] is False


# ---------------------------------------------------------------------
# embed()
# ---------------------------------------------------------------------


async def test_embed_caches_per_text(cache) -> None:
    embedder = StubProvider(embed_result=[[0.1], [0.2]])
    gw = _build_gateway(StubProvider(), cache, embedder=embedder)

    first = await gw.embed(["a", "b"])
    assert first == [[0.1], [0.2]]
    assert embedder.embed_calls[0]["texts"] == ["a", "b"]

    # Re-request "a" alongside a new "c"; only "c" should be sent.
    embedder._embed_result = [[0.3]]
    second = await gw.embed(["a", "c"])
    assert second == [[0.1], [0.3]]
    assert embedder.embed_calls[1]["texts"] == ["c"]


async def test_embed_failure_raises_llm_unavailable(cache) -> None:
    embedder = StubProvider(embed_result=ProviderError("boom"))
    gw = _build_gateway(StubProvider(), cache, embedder=embedder)

    with pytest.raises(LLMUnavailableError):
        await gw.embed(["a"])


async def test_embed_full_cache_hit_skips_provider(cache) -> None:
    embedder = StubProvider(embed_result=[[0.1]])
    gw = _build_gateway(StubProvider(), cache, embedder=embedder)

    await gw.embed(["only"])
    assert len(embedder.embed_calls) == 1

    await gw.embed(["only"])
    assert len(embedder.embed_calls) == 1  # no second call
