"""Unit tests for DenialService.

The retriever and LLM gateway are both stubbed so the only behaviour
under test is the orchestration: prompt rendering, JSON parsing,
confidence derivation, and source filtering.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.llm.gateway import LLMResponse
from app.llm.retrievers.types import CARC_RARC_NAMESPACE, RetrievedChunk
from app.services.denial_schemas import DenialExplainRequest
from app.services.denial_service import (
    DenialService,
    MalformedLLMOutputError,
    _code_matches,
    _normalize_code,
)

# ---------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------


class StubRetriever:
    """Returns a scripted chunk list and records the call args."""

    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self._chunks = chunks
        self.calls: list[dict[str, Any]] = []

    async def search(
        self,
        query: str,
        namespace: str,
        filters: dict[str, Any] | None = None,
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        self.calls.append(
            {"query": query, "namespace": namespace, "filters": filters, "top_k": top_k}
        )
        return list(self._chunks)


class StubGateway:
    """Returns a scripted LLMResponse and records the call args."""

    def __init__(self, content: str, *, model: str = "claude-sonnet-4-6") -> None:
        self._content = content
        self._model = model
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self,
        prompt: str,
        *,
        model: str = "claude-sonnet-4-6",
        max_tokens: int = 1000,
        temperature: float = 0.2,
        response_format: str = "text",
        user_id: str | None = None,
        cache_key: str | None = None,
        ttl_seconds: int | None = None,
    ) -> LLMResponse:
        self.calls.append(
            {
                "prompt": prompt,
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "response_format": response_format,
                "user_id": user_id,
            }
        )
        return LLMResponse(
            content=self._content,
            model=self._model,
            prompt_tokens=120,
            completion_tokens=300,
            cost_cents=4.86,
            latency_ms=1200,
            cache_hit=False,
        )


# ---------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------


def _chunk(
    *, id: int, source_id: str, code: str, code_type: str, text: str
) -> RetrievedChunk:
    return RetrievedChunk(
        id=id,
        namespace=CARC_RARC_NAMESPACE,
        source_id=source_id,
        chunk_text=text,
        score=0.5,
        metadata={"code_type": code_type, "code": code},
    )


CARC_4 = _chunk(
    id=4,
    source_id="CARC-4",
    code="4",
    code_type="CARC",
    text=(
        "Code: CARC-4 (also referenced as CO-4, PR-4)\n"
        "Type: Claim Adjustment Reason Code (CARC)\n"
        "Description: The procedure code is inconsistent with the modifier used."
    ),
)

RARC_N519 = _chunk(
    id=519,
    source_id="RARC-N519",
    code="N519",
    code_type="RARC",
    text=(
        "Code: RARC-N519\nType: Remittance Advice Remark Code (RARC)\n"
        "Description: Invalid combination of HCPCS modifiers."
    ),
)


def _valid_llm_json(cited: list[str] | None = None) -> str:
    return json.dumps(
        {
            "explanation": "The modifier on the line does not match the CPT code.",
            "root_cause": "Wrong modifier appended at coding time.",
            "next_steps": [
                "Pull the original chart note.",
                "Verify the correct modifier per CPT guidance.",
                "Resubmit with the corrected modifier.",
            ],
            "appeal_letter_draft": (
                "[PROVIDER NAME]\n[DATE]\n\nRe: Appeal of Claim Denial — "
                "Patient: [PATIENT NAME], Claim #: [CLAIM NUMBER]\n\n"
                "We are formally appealing the denial of the above claim..."
            ),
            "cited_codes": cited if cited is not None else ["CARC-4"],
        }
    )


def _service(
    *, chunks: list[RetrievedChunk] | None = None, llm_content: str | None = None
) -> tuple[DenialService, StubRetriever, StubGateway]:
    retriever = StubRetriever(chunks if chunks is not None else [CARC_4])
    gateway = StubGateway(llm_content if llm_content is not None else _valid_llm_json())
    service = DenialService(retriever=retriever, gateway=gateway)  # type: ignore[arg-type]
    return service, retriever, gateway


# ---------------------------------------------------------------------
# Code normalization
# ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "user_input,expected",
    [
        ("CO-4", "4"),
        ("co-4", "4"),
        ("CARC-4", "4"),
        ("4", "4"),
        ("PR-204", "204"),
        ("N519", "N519"),
        ("RARC-N519", "N519"),
        ("n519", "N519"),
    ],
)
def test_normalize_code(user_input: str, expected: str) -> None:
    assert _normalize_code(user_input) == expected


def test_code_matches_against_chunk_metadata() -> None:
    assert _code_matches(CARC_4, "CO-4")
    assert _code_matches(CARC_4, "CARC-4")
    assert _code_matches(CARC_4, "4")
    assert _code_matches(RARC_N519, "N519")
    assert _code_matches(RARC_N519, "rarc-n519")
    assert not _code_matches(CARC_4, "11")
    assert not _code_matches(CARC_4, "N519")


# ---------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------


async def test_explain_returns_parsed_payload_with_llm_metadata() -> None:
    service, _retriever, gateway = _service()
    resp = await service.explain(
        DenialExplainRequest(carc_code="CO-4"), user_id="user-1"
    )

    assert resp.explanation.startswith("The modifier")
    assert len(resp.next_steps) == 3
    assert "[PATIENT NAME]" in resp.appeal_letter_draft
    assert resp.llm_metadata.model == "claude-sonnet-4-6"
    assert resp.llm_metadata.cost_cents == 4.86
    assert resp.llm_metadata.latency_ms == 1200
    assert resp.llm_metadata.cache_hit is False
    # Gateway was asked for JSON output at low temperature.
    assert gateway.calls[0]["response_format"] == "json"
    assert gateway.calls[0]["temperature"] == 0.1
    assert gateway.calls[0]["user_id"] == "user-1"


async def test_retrieval_query_includes_codes_and_context() -> None:
    service, retriever, _ = _service()
    await service.explain(
        DenialExplainRequest(
            carc_code="CO-4",
            rarc_code="N519",
            payer="Aetna",
            claim_context="Office visit on 2026-02-10",
        )
    )
    query = retriever.calls[0]["query"]
    assert "CO-4" in query
    assert "N519" in query
    assert "Office visit" in query
    assert retriever.calls[0]["namespace"] == CARC_RARC_NAMESPACE


# ---------------------------------------------------------------------
# Confidence derivation
# ---------------------------------------------------------------------


async def test_confidence_high_when_carc_matched_and_secondary_present() -> None:
    service, *_ = _service(chunks=[CARC_4, RARC_N519])
    resp = await service.explain(
        DenialExplainRequest(carc_code="CO-4", rarc_code="N519")
    )
    assert resp.confidence == "high"


async def test_confidence_medium_when_only_carc_matches() -> None:
    service, *_ = _service(chunks=[CARC_4])
    resp = await service.explain(DenialExplainRequest(carc_code="CO-4"))
    assert resp.confidence == "medium"


async def test_confidence_low_when_no_retrieval() -> None:
    service, *_ = _service(chunks=[])
    resp = await service.explain(DenialExplainRequest(carc_code="CO-9999"))
    assert resp.confidence == "low"


async def test_confidence_low_when_carc_not_in_retrieved() -> None:
    # Retriever returned chunks (semantic neighbours) but none match the
    # exact CARC the user asked about.
    service, *_ = _service(chunks=[RARC_N519])
    resp = await service.explain(DenialExplainRequest(carc_code="CO-9999"))
    assert resp.confidence == "low"


# ---------------------------------------------------------------------
# Source filtering
# ---------------------------------------------------------------------


async def test_sources_filtered_to_cited_codes() -> None:
    service, *_ = _service(
        chunks=[CARC_4, RARC_N519],
        llm_content=_valid_llm_json(cited=["CARC-4"]),
    )
    resp = await service.explain(
        DenialExplainRequest(carc_code="CO-4", rarc_code="N519")
    )
    assert [s.code for s in resp.sources] == ["CARC-4"]
    assert "CO-4" in resp.sources[0].excerpt


async def test_hallucinated_cite_is_dropped() -> None:
    service, *_ = _service(
        chunks=[CARC_4],
        llm_content=_valid_llm_json(cited=["CARC-4", "CARC-9999"]),
    )
    resp = await service.explain(DenialExplainRequest(carc_code="CO-4"))
    assert [s.code for s in resp.sources] == ["CARC-4"]


async def test_no_cites_means_empty_sources() -> None:
    service, *_ = _service(
        chunks=[CARC_4],
        llm_content=_valid_llm_json(cited=[]),
    )
    resp = await service.explain(DenialExplainRequest(carc_code="CO-4"))
    assert resp.sources == []


async def test_excerpt_truncated() -> None:
    long_text = "Code: CARC-4\n" + ("x" * 2000)
    long_chunk = _chunk(
        id=4, source_id="CARC-4", code="4", code_type="CARC", text=long_text
    )
    service, *_ = _service(
        chunks=[long_chunk], llm_content=_valid_llm_json(cited=["CARC-4"])
    )
    resp = await service.explain(DenialExplainRequest(carc_code="CO-4"))
    assert len(resp.sources[0].excerpt) <= 400
    assert resp.sources[0].excerpt.endswith("…")


# ---------------------------------------------------------------------
# Malformed LLM output
# ---------------------------------------------------------------------


async def test_malformed_json_raises() -> None:
    service, *_ = _service(llm_content="not json at all")
    with pytest.raises(MalformedLLMOutputError):
        await service.explain(DenialExplainRequest(carc_code="CO-4"))


async def test_missing_required_field_raises() -> None:
    bad = json.dumps(
        {
            # explanation missing
            "root_cause": "x",
            "next_steps": ["a"],
            "appeal_letter_draft": "letter",
            "cited_codes": ["CARC-4"],
        }
    )
    service, *_ = _service(llm_content=bad)
    with pytest.raises(MalformedLLMOutputError):
        await service.explain(DenialExplainRequest(carc_code="CO-4"))


async def test_empty_next_steps_raises() -> None:
    bad = json.dumps(
        {
            "explanation": "x",
            "root_cause": "y",
            "next_steps": [],
            "appeal_letter_draft": "z",
            "cited_codes": [],
        }
    )
    service, *_ = _service(llm_content=bad)
    with pytest.raises(MalformedLLMOutputError):
        await service.explain(DenialExplainRequest(carc_code="CO-4"))


async def test_json_wrapped_in_fences_still_parses() -> None:
    fenced = f"```json\n{_valid_llm_json()}\n```"
    service, *_ = _service(llm_content=fenced)
    resp = await service.explain(DenialExplainRequest(carc_code="CO-4"))
    assert resp.explanation.startswith("The modifier")
