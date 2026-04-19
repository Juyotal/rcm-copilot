"""Integration tests for POST /api/v1/denials/explain.

Runs the request through the real FastAPI router, dependency wiring,
Pydantic validation, and DenialService. Only the LLM gateway is stubbed
(network would otherwise be required). A small in-process fake engine
backs a real HybridRetriever so we exercise the full retrieval-to-API
path end-to-end.
"""

from __future__ import annotations

import json
import math
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_denial_service
from app.auth.deps import get_user_repository, get_verifier
from app.llm.gateway import LLMResponse, LLMUnavailableError
from app.llm.retrievers.hybrid_retriever import HybridRetriever
from app.llm.retrievers.types import CARC_RARC_NAMESPACE
from app.main import app
from app.services.denial_service import DenialService
from tests.auth.fakes import FakeUserRepository, FakeVerifier


# ---------------------------------------------------------------------
# Minimal in-process pgvector + FTS fake.
#
# Mirrors the structure used in tests/llm/retrievers/conftest.py but
# stays self-contained so this test module is hermetic.
# ---------------------------------------------------------------------


_VOCAB = ("modifier", "deductible", "authorization")


def _embed(*concepts: str) -> list[float]:
    v = [0.0] * len(_VOCAB)
    for c in concepts:
        v[_VOCAB.index(c)] = 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


_ROWS = [
    {
        "id": 4,
        "namespace": CARC_RARC_NAMESPACE,
        "source_id": "CARC-4",
        "chunk_text": (
            "Code: CARC-4 (also referenced as CO-4, PR-4)\n"
            "Type: Claim Adjustment Reason Code (CARC)\n"
            "Description: The procedure code is inconsistent with the modifier used."
        ),
        "metadata": {"code_type": "CARC", "code": "4"},
        "embedding": _embed("modifier"),
    },
    {
        "id": 1,
        "namespace": CARC_RARC_NAMESPACE,
        "source_id": "CARC-1",
        "chunk_text": (
            "Code: CARC-1 (also referenced as CO-1, PR-1)\n"
            "Type: Claim Adjustment Reason Code (CARC)\nDescription: Deductible Amount."
        ),
        "metadata": {"code_type": "CARC", "code": "1"},
        "embedding": _embed("deductible"),
    },
]


class _FakeGateway:
    async def embed(
        self, texts: list[str], model: str = "text-embedding-3-small"
    ) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            tl = t.lower()
            concepts = [c for c in _VOCAB if c in tl]
            # The retrieval query for "CO-4" has no vocabulary hits — fall
            # back to a zero vector and let the FTS leg do the work.
            out.append(_embed(*concepts) if concepts else [0.0] * len(_VOCAB))
        return out


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def __iter__(self):  # noqa: ANN204
        for r in self._rows:
            yield type("Row", (), {"_mapping": r})()


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return 1.0 - dot / ((math.sqrt(sum(x * x for x in a)) or 1.0) * (math.sqrt(sum(x * x for x in b)) or 1.0))


def _fts_score(query: str, text: str) -> float:
    q = {t for t in _tokenize(query)}
    c = {t for t in _tokenize(text)}
    if not q or not q.issubset(c):
        return 0.0
    return len(q & c) / (math.log(1 + len(c)) or 1.0)


def _tokenize(s: str) -> list[str]:
    import re

    out: list[str] = []
    for tok in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", s.lower()):
        out.append(tok)
        if "-" in tok:
            out.extend(tok.split("-"))
    return out


class _FakeConn:
    async def __aenter__(self) -> "_FakeConn":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None

    async def execute(self, stmt: Any, params: dict[str, Any]) -> _FakeResult:
        sql = str(stmt)
        rows = [r for r in _ROWS if r["namespace"] == params["ns"]]
        if "embedding <=>" in sql:
            target = [float(x) for x in params["emb"].strip("[]").split(",") if x]
            ranked = sorted(rows, key=lambda r: _cosine(r["embedding"], target))
        else:
            ranked = sorted(
                (r for r in rows if _fts_score(params["q"], r["chunk_text"]) > 0),
                key=lambda r: -_fts_score(params["q"], r["chunk_text"]),
            )
        return _FakeResult([{k: v for k, v in r.items() if k != "embedding"} for r in ranked[: params["limit"]]])


class _FakeEngine:
    def connect(self) -> _FakeConn:
        return _FakeConn()


# ---------------------------------------------------------------------
# LLM stub — the only thing we mock.
# ---------------------------------------------------------------------


def _llm_response(
    *,
    content: str | None = None,
    cited: list[str] | None = None,
) -> LLMResponse:
    if content is None:
        content = json.dumps(
            {
                "explanation": "Procedure code and modifier are inconsistent.",
                "root_cause": "Wrong modifier appended.",
                "next_steps": ["Pull the chart", "Fix modifier", "Resubmit"],
                "appeal_letter_draft": (
                    "[PROVIDER NAME] – [DATE]\nRe: Claim #: [CLAIM NUMBER]\n"
                    "We are formally appealing the denial..."
                ),
                "cited_codes": cited if cited is not None else ["CARC-4"],
            }
        )
    return LLMResponse(
        content=content,
        model="claude-sonnet-4-6",
        prompt_tokens=180,
        completion_tokens=320,
        cost_cents=5.21,
        latency_ms=980,
        cache_hit=False,
    )


class _StubLLM:
    def __init__(self, response: LLMResponse | Exception) -> None:
        self._response = response
        self.calls: list[dict[str, Any]] = []

    async def complete(self, prompt: str, **kw: Any) -> LLMResponse:
        self.calls.append({"prompt": prompt, **kw})
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    async def embed(self, texts: list[str], model: str = "text-embedding-3-small") -> list[list[float]]:
        # The HybridRetriever uses this; route through the fake gateway.
        return await _FakeGateway().embed(texts, model=model)


# ---------------------------------------------------------------------
# FastAPI override
# ---------------------------------------------------------------------


def _install_service(llm_response: LLMResponse | Exception) -> _StubLLM:
    stub = _StubLLM(llm_response)
    retriever = HybridRetriever(stub, _FakeEngine())  # type: ignore[arg-type]
    service = DenialService(retriever=retriever, gateway=stub)  # type: ignore[arg-type]

    app.dependency_overrides[get_denial_service] = lambda: service
    return stub


@pytest.fixture(autouse=True)
def _install_auth():
    """All requests in this module include a valid bearer token.

    The auth gate is exercised separately in tests/auth/test_auth.py;
    here we just want past the gate so the denial logic itself stays
    the focus of these tests.
    """
    verifier = FakeVerifier()
    verifier.register("test-token", clerk_user_id="user_test", email="t@example.com")
    repo = FakeUserRepository()
    app.dependency_overrides[get_verifier] = lambda: verifier
    app.dependency_overrides[get_user_repository] = lambda: repo
    yield
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------


async def _post(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post(
            "/api/v1/denials/explain",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )
    return r.status_code, r.json()


async def test_happy_path_returns_structured_response() -> None:
    _install_service(_llm_response(cited=["CARC-4"]))

    status, body = await _post({"carc_code": "CO-4", "payer": "Aetna"})

    assert status == 200
    assert body["explanation"]
    assert body["root_cause"]
    assert len(body["next_steps"]) >= 1
    assert "[PATIENT NAME" in body["appeal_letter_draft"] or "[CLAIM NUMBER" in body["appeal_letter_draft"]
    assert body["confidence"] in {"high", "medium", "low"}
    assert body["sources"] and body["sources"][0]["code"] == "CARC-4"
    assert body["llm_metadata"]["model"] == "claude-sonnet-4-6"
    assert body["llm_metadata"]["cost_cents"] == 5.21


async def test_sources_populated_from_real_retrieval() -> None:
    # The FTS leg should anchor on "CO-4" and surface CARC-4 from the
    # in-process fixture. The endpoint then echoes it back as a source.
    _install_service(_llm_response(cited=["CARC-4"]))
    _status, body = await _post({"carc_code": "CO-4"})
    assert [s["code"] for s in body["sources"]] == ["CARC-4"]
    assert "modifier" in body["sources"][0]["excerpt"].lower()


async def test_unknown_code_returns_low_confidence_not_error() -> None:
    _install_service(_llm_response(cited=[]))
    status, body = await _post({"carc_code": "CO-99999"})
    assert status == 200
    assert body["confidence"] == "low"


async def test_blank_carc_code_returns_400() -> None:
    status, _ = await _post({"carc_code": ""})
    assert status == 422  # FastAPI surfaces Pydantic validation as 422


async def test_missing_carc_code_returns_422() -> None:
    status, _ = await _post({"payer": "Aetna"})
    assert status == 422


async def test_malformed_llm_output_returns_502() -> None:
    _install_service(_llm_response(content="this is not json"))
    status, body = await _post({"carc_code": "CO-4"})
    assert status == 502
    assert "malformed" in body["detail"].lower()


async def test_llm_unavailable_returns_502() -> None:
    _install_service(LLMUnavailableError("provider exhausted"))
    status, body = await _post({"carc_code": "CO-4"})
    assert status == 502
    assert "unavailable" in body["detail"].lower()
