from __future__ import annotations

from typing import Literal

import openai
from openai import AsyncOpenAI

from app.llm.providers.base import BaseLLMProvider, ProviderError, ProviderTimeoutError
from app.llm.providers.types import Message, ProviderResult


class OpenAIProvider(BaseLLMProvider):
    name = "openai"

    def __init__(self, api_key: str, client: AsyncOpenAI | None = None) -> None:
        self._client = client or AsyncOpenAI(api_key=api_key)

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
        kwargs: dict[str, object] = {
            "model": model,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout,
        }
        if response_format == "json":
            kwargs["response_format"] = {"type": "json_object"}

        try:
            resp = await self._client.chat.completions.create(**kwargs)
        except openai.APITimeoutError as exc:
            raise ProviderTimeoutError(str(exc)) from exc
        except openai.APIError as exc:
            raise ProviderError(str(exc)) from exc

        choice = resp.choices[0]
        usage = resp.usage
        return ProviderResult(
            content=choice.message.content or "",
            model=resp.model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

    async def embed(
        self,
        texts: list[str],
        *,
        model: str,
        timeout: float,
    ) -> list[list[float]]:
        try:
            resp = await self._client.embeddings.create(
                model=model, input=texts, timeout=timeout
            )
        except openai.APITimeoutError as exc:
            raise ProviderTimeoutError(str(exc)) from exc
        except openai.APIError as exc:
            raise ProviderError(str(exc)) from exc
        return [item.embedding for item in resp.data]
