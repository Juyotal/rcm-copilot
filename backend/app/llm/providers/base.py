from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

from app.llm.providers.types import Message, ProviderResult


class ProviderError(Exception):
    """Base class for provider-side failures."""


class ProviderTimeoutError(ProviderError):
    """Raised when a provider call exceeds its timeout."""


class BaseLLMProvider(ABC):
    """Provider-agnostic interface. Implementations wrap a vendor SDK
    and translate to/from our normalized types."""

    name: str

    @abstractmethod
    async def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        response_format: Literal["text", "json"],
        timeout: float,
    ) -> ProviderResult: ...

    @abstractmethod
    async def embed(
        self,
        texts: list[str],
        *,
        model: str,
        timeout: float,
    ) -> list[list[float]]: ...
