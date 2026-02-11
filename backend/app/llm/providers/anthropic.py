from __future__ import annotations

from typing import Literal

import anthropic
from anthropic import AsyncAnthropic

from app.llm.providers.base import BaseLLMProvider, ProviderError, ProviderTimeoutError
from app.llm.providers.types import Message, ProviderResult


class AnthropicProvider(BaseLLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, client: AsyncAnthropic | None = None) -> None:
        self._client = client or AsyncAnthropic(api_key=api_key)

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
        # Anthropic separates the system prompt from the message list.
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        convo = [m for m in messages if m["role"] != "system"]

        if response_format == "json":
            # Anthropic doesn't have a strict json mode; nudge via system prompt.
            system_parts.append(
                "Respond with a single valid JSON object and no surrounding prose."
            )

        try:
            resp = await self._client.messages.create(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system="\n\n".join(system_parts) if system_parts else anthropic.NOT_GIVEN,
                messages=[{"role": m["role"], "content": m["content"]} for m in convo],
                timeout=timeout,
            )
        except anthropic.APITimeoutError as exc:
            raise ProviderTimeoutError(str(exc)) from exc
        except anthropic.APIError as exc:
            raise ProviderError(str(exc)) from exc

        # Concatenate any text blocks the SDK returned.
        text = "".join(
            block.text for block in resp.content if getattr(block, "type", None) == "text"
        )
        return ProviderResult(
            content=text,
            model=resp.model,
            prompt_tokens=resp.usage.input_tokens,
            completion_tokens=resp.usage.output_tokens,
        )

    async def embed(
        self,
        texts: list[str],
        *,
        model: str,
        timeout: float,
    ) -> list[list[float]]:
        # Anthropic does not currently expose a first-party embeddings API.
        raise ProviderError("Anthropic provider does not support embeddings; use OpenAI.")
