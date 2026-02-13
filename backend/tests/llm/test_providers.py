from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import anthropic
import openai
import pytest

from app.llm.providers import AnthropicProvider, OpenAIProvider
from app.llm.providers.base import ProviderError, ProviderTimeoutError


# ---------------------------------------------------------------------
# Anthropic provider
# ---------------------------------------------------------------------


def _anthropic_response(text: str = "hello", model: str = "claude-sonnet-4-6"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        model=model,
        usage=SimpleNamespace(input_tokens=12, output_tokens=4),
    )


async def test_anthropic_complete_returns_normalized_result() -> None:
    client = SimpleNamespace(
        messages=SimpleNamespace(create=AsyncMock(return_value=_anthropic_response()))
    )
    provider = AnthropicProvider(api_key="x", client=client)  # type: ignore[arg-type]

    result = await provider.complete(
        [{"role": "user", "content": "hi"}],
        model="claude-sonnet-4-6",
        max_tokens=100,
        temperature=0.2,
        response_format="text",
        timeout=5.0,
    )

    assert result.content == "hello"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 4
    assert result.model == "claude-sonnet-4-6"


async def test_anthropic_complete_separates_system_messages() -> None:
    create = AsyncMock(return_value=_anthropic_response())
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    provider = AnthropicProvider(api_key="x", client=client)  # type: ignore[arg-type]

    await provider.complete(
        [
            {"role": "system", "content": "be terse"},
            {"role": "user", "content": "hi"},
        ],
        model="claude-sonnet-4-6",
        max_tokens=100,
        temperature=0.2,
        response_format="text",
        timeout=5.0,
    )

    kwargs = create.await_args.kwargs
    assert kwargs["system"] == "be terse"
    assert kwargs["messages"] == [{"role": "user", "content": "hi"}]


async def test_anthropic_json_mode_appends_nudge() -> None:
    create = AsyncMock(return_value=_anthropic_response())
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    provider = AnthropicProvider(api_key="x", client=client)  # type: ignore[arg-type]

    await provider.complete(
        [{"role": "user", "content": "hi"}],
        model="claude-sonnet-4-6",
        max_tokens=100,
        temperature=0.2,
        response_format="json",
        timeout=5.0,
    )

    kwargs = create.await_args.kwargs
    assert "JSON" in kwargs["system"]


async def test_anthropic_timeout_translates_to_provider_timeout() -> None:
    err = anthropic.APITimeoutError(request=SimpleNamespace())  # type: ignore[arg-type]
    client = SimpleNamespace(
        messages=SimpleNamespace(create=AsyncMock(side_effect=err))
    )
    provider = AnthropicProvider(api_key="x", client=client)  # type: ignore[arg-type]

    with pytest.raises(ProviderTimeoutError):
        await provider.complete(
            [{"role": "user", "content": "hi"}],
            model="claude-sonnet-4-6",
            max_tokens=10,
            temperature=0.2,
            response_format="text",
            timeout=1.0,
        )


async def test_anthropic_embed_raises() -> None:
    provider = AnthropicProvider(api_key="x", client=SimpleNamespace())  # type: ignore[arg-type]
    with pytest.raises(ProviderError):
        await provider.embed(["hi"], model="x", timeout=1.0)


# ---------------------------------------------------------------------
# OpenAI provider
# ---------------------------------------------------------------------


def _openai_chat_response(text: str = "ok", model: str = "gpt-4o-mini"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        model=model,
        usage=SimpleNamespace(prompt_tokens=7, completion_tokens=3),
    )


async def test_openai_complete_returns_normalized_result() -> None:
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=AsyncMock(return_value=_openai_chat_response()))
        )
    )
    provider = OpenAIProvider(api_key="x", client=client)  # type: ignore[arg-type]

    result = await provider.complete(
        [{"role": "user", "content": "hi"}],
        model="gpt-4o-mini",
        max_tokens=100,
        temperature=0.2,
        response_format="text",
        timeout=5.0,
    )
    assert result.content == "ok"
    assert result.prompt_tokens == 7
    assert result.completion_tokens == 3


async def test_openai_json_mode_sets_response_format() -> None:
    create = AsyncMock(return_value=_openai_chat_response())
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    provider = OpenAIProvider(api_key="x", client=client)  # type: ignore[arg-type]

    await provider.complete(
        [{"role": "user", "content": "hi"}],
        model="gpt-4o-mini",
        max_tokens=10,
        temperature=0.2,
        response_format="json",
        timeout=1.0,
    )

    kwargs = create.await_args.kwargs
    assert kwargs["response_format"] == {"type": "json_object"}


async def test_openai_timeout_translates_to_provider_timeout() -> None:
    err = openai.APITimeoutError(request=SimpleNamespace())  # type: ignore[arg-type]
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=err)))
    )
    provider = OpenAIProvider(api_key="x", client=client)  # type: ignore[arg-type]

    with pytest.raises(ProviderTimeoutError):
        await provider.complete(
            [{"role": "user", "content": "hi"}],
            model="gpt-4o-mini",
            max_tokens=10,
            temperature=0.2,
            response_format="text",
            timeout=1.0,
        )


async def test_openai_embed_returns_vectors() -> None:
    response = SimpleNamespace(
        data=[SimpleNamespace(embedding=[0.1, 0.2]), SimpleNamespace(embedding=[0.3, 0.4])]
    )
    client = SimpleNamespace(
        embeddings=SimpleNamespace(create=AsyncMock(return_value=response))
    )
    provider = OpenAIProvider(api_key="x", client=client)  # type: ignore[arg-type]

    vectors = await provider.embed(["a", "b"], model="text-embedding-3-small", timeout=1.0)
    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
