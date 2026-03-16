"""Pydantic schemas for the Denial Decoder feature.

Three layers of models live here:

  1. Inbound API contract  — `DenialExplainRequest`.
  2. LLM JSON payload      — `LLMDenialPayload` (what the model returns
     after we ask it for response_format="json").
  3. Outbound API contract — `DenialExplainResponse`, which combines the
     parsed LLM payload with a derived confidence label and gateway
     bookkeeping (model, cost, latency).

Keeping them in one file is deliberate: the service is small enough that
splitting layers across modules adds more import noise than clarity.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Confidence = Literal["high", "medium", "low"]


class Source(BaseModel):
    """A single retrieved chunk cited in the explanation.

    `code` mirrors the chunk's `source_id` (e.g. "CARC-4") so the UI can
    show "Cited: CARC-4" without exposing internal row ids. `excerpt` is
    the truncated chunk text — we cap it in the service to keep payloads
    light.
    """

    code: str
    excerpt: str


class DenialExplainRequest(BaseModel):
    """POST /api/v1/denials/explain body.

    Only `carc_code` is required. `rarc_code` and `payer` refine the
    retrieval and prompt; `claim_context` is optional free text the
    biller can paste (denial line item, claim notes, etc.).
    """

    carc_code: str = Field(..., min_length=1, max_length=32)
    rarc_code: str | None = Field(default=None, max_length=32)
    payer: str | None = Field(default=None, max_length=128)
    claim_context: str | None = Field(default=None, max_length=4000)

    @field_validator("carc_code", "rarc_code")
    @classmethod
    def _strip_code(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("code must not be blank")
        return v

    @field_validator("payer", "claim_context")
    @classmethod
    def _strip_optional(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        return v or None


class LLMDenialPayload(BaseModel):
    """The exact JSON shape the LLM is asked to return.

    Kept separate from the API response so we can evolve presentation
    fields (e.g. `confidence`, `llm_metadata`) without forcing the prompt
    to change. The LLM is told to cite sources by code; we validate
    those against the actually-retrieved chunks downstream.
    """

    explanation: str = Field(..., min_length=1)
    root_cause: str = Field(..., min_length=1)
    next_steps: list[str] = Field(..., min_length=1)
    appeal_letter_draft: str = Field(..., min_length=1)
    cited_codes: list[str] = Field(default_factory=list)


class LLMMetadata(BaseModel):
    model: str
    cost_cents: float
    latency_ms: int
    cache_hit: bool


class DenialExplainResponse(BaseModel):
    """POST /api/v1/denials/explain response body."""

    explanation: str
    root_cause: str
    next_steps: list[str]
    appeal_letter_draft: str
    confidence: Confidence
    sources: list[Source]
    llm_metadata: LLMMetadata
