"""Single source of truth for per-model token pricing.

All prices are expressed in **cents per 1,000 tokens** so that downstream
math stays integer-friendly when summed into the `llm_calls.cost_cents`
column.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPricing:
    prompt_cents_per_1k: float
    completion_cents_per_1k: float


# Update this table in one place when prices change.
# Numbers reflect public list pricing as of 2026-02 and may need refreshing.
MODEL_PRICING: dict[str, ModelPricing] = {
    # Anthropic
    "claude-opus-4-7": ModelPricing(1500.0, 7500.0),
    "claude-sonnet-4-6": ModelPricing(300.0, 1500.0),
    "claude-haiku-4-5-20251001": ModelPricing(80.0, 400.0),
    # OpenAI chat
    "gpt-4o": ModelPricing(250.0, 1000.0),
    "gpt-4o-mini": ModelPricing(15.0, 60.0),
    # OpenAI embeddings (only prompt side is billed)
    "text-embedding-3-small": ModelPricing(2.0, 0.0),
    "text-embedding-3-large": ModelPricing(13.0, 0.0),
}


class UnknownModelError(KeyError):
    """Raised when a model is missing from MODEL_PRICING."""


def pricing_for(model: str) -> ModelPricing:
    try:
        return MODEL_PRICING[model]
    except KeyError as exc:
        raise UnknownModelError(
            f"No pricing entry for model {model!r}; add it to MODEL_PRICING."
        ) from exc


def cost_cents(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    p = pricing_for(model)
    return (
        prompt_tokens * p.prompt_cents_per_1k / 1000.0
        + completion_tokens * p.completion_cents_per_1k / 1000.0
    )
