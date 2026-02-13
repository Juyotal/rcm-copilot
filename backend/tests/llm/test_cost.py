from __future__ import annotations

import pytest

from app.llm.cost import MODEL_PRICING, UnknownModelError, cost_cents, pricing_for


def test_pricing_for_known_model_returns_entry() -> None:
    p = pricing_for("claude-sonnet-4-6")
    assert p.prompt_cents_per_1k == 300.0
    assert p.completion_cents_per_1k == 1500.0


def test_pricing_for_unknown_model_raises() -> None:
    with pytest.raises(UnknownModelError):
        pricing_for("definitely-not-a-real-model")


def test_cost_cents_combines_prompt_and_completion() -> None:
    # gpt-4o-mini: 15c/1k prompt, 60c/1k completion.
    cost = cost_cents("gpt-4o-mini", prompt_tokens=2000, completion_tokens=500)
    # 2 * 15 + 0.5 * 60 == 60.0
    assert cost == pytest.approx(60.0)


def test_cost_cents_zero_tokens_is_zero() -> None:
    assert cost_cents("gpt-4o-mini", 0, 0) == 0.0


def test_embeddings_are_prompt_only() -> None:
    cost = cost_cents("text-embedding-3-small", prompt_tokens=10_000, completion_tokens=0)
    # 10 * 2 == 20.0
    assert cost == pytest.approx(20.0)


def test_pricing_table_has_required_models() -> None:
    # Guards against accidental deletion of models the gateway defaults to.
    required = {
        "claude-sonnet-4-6",
        "gpt-4o-mini",
        "text-embedding-3-small",
    }
    assert required.issubset(MODEL_PRICING.keys())
