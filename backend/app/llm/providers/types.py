from __future__ import annotations

from typing import Literal, TypedDict

from pydantic import BaseModel

Role = Literal["system", "user", "assistant"]


class Message(TypedDict):
    role: Role
    content: str


class ProviderResult(BaseModel):
    """Raw, normalized output from a provider before the gateway adds
    cost/cache/latency metadata."""

    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
