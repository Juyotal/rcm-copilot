"""Integration test: full gateway -> real SDK -> stubbed HTTP transport.

Uses respx to intercept httpx requests at the transport layer, so the
anthropic and openai SDKs run their actual serialization, retries, and
response parsing — only the network is stubbed. This catches breakage
that pure mocks (test_providers.py) cannot, like SDK API changes or
malformed request payloads.
"""

from __future__ import annotations

import httpx
import pytest
import respx
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from app.llm.cache import LLMCache
from app.llm.gateway import LLMGateway
from app.llm.providers import AnthropicProvider, OpenAIProvider


@pytest.fixture
def anthropic_gateway(cache: LLMCache) -> LLMGateway:
    client = AsyncAnthropic(api_key="test-key")
    embedder_client = AsyncOpenAI(api_key="test-key")
    return LLMGateway(
        primary=AnthropicProvider(api_key="test-key", client=client),
        embedder=OpenAIProvider(api_key="test-key", client=embedder_client),
        cache=cache,
        engine=None,
        request_timeout_seconds=5.0,
    )


@respx.mock
async def test_full_completion_round_trip_against_stub(
    anthropic_gateway: LLMGateway,
) -> None:
    respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "msg_01",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-4-6",
                "content": [{"type": "text", "text": "pong"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 8, "output_tokens": 2},
            },
        )
    )

    resp = await anthropic_gateway.complete("ping", model="claude-sonnet-4-6")

    assert resp.content == "pong"
    assert resp.prompt_tokens == 8
    assert resp.completion_tokens == 2
    assert resp.cache_hit is False
    # 8 * 0.3 + 2 * 1.5 == 5.4
    assert resp.cost_cents == pytest.approx(5.4)


@respx.mock
async def test_cache_hit_does_not_call_upstream(
    anthropic_gateway: LLMGateway,
) -> None:
    route = respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "msg_02",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-4-6",
                "content": [{"type": "text", "text": "cached-pong"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 5, "output_tokens": 3},
            },
        )
    )

    first = await anthropic_gateway.complete("same prompt")
    second = await anthropic_gateway.complete("same prompt")

    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.content == "cached-pong"
    assert route.call_count == 1


@respx.mock
async def test_embeddings_round_trip_against_stub(
    anthropic_gateway: LLMGateway,
) -> None:
    respx.post("https://api.openai.com/v1/embeddings").mock(
        return_value=httpx.Response(
            200,
            json={
                "object": "list",
                "model": "text-embedding-3-small",
                "data": [
                    {"object": "embedding", "index": 0, "embedding": [0.1, 0.2, 0.3]},
                    {"object": "embedding", "index": 1, "embedding": [0.4, 0.5, 0.6]},
                ],
                "usage": {"prompt_tokens": 4, "total_tokens": 4},
            },
        )
    )

    vectors = await anthropic_gateway.embed(["alpha", "beta"])

    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
