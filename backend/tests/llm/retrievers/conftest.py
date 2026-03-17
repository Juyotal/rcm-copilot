"""Fixtures: an in-memory fake of just enough Postgres for HybridRetriever.

The fake parses the two SQL strings the retriever emits — vector ORDER BY
and FTS ts_rank — and executes them against a Python list of rows. This
lets us assert end-to-end retrieval behaviour (RRF, top-k, ranking) on
the ~10-row fixture dataset without spinning up Postgres + pgvector.

Real-Postgres integration is a separate concern; the spec asks us to
verify behavior, not to also re-prove that pgvector's HNSW works.
"""

from __future__ import annotations

import math
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import pytest_asyncio

from app.llm.gateway import LLMGateway
from app.llm.retrievers.hybrid_retriever import HybridRetriever
from app.llm.retrievers.types import CARC_RARC_NAMESPACE

# Tiny synthetic embedding space — one slot per concept. The retriever
# never inspects the dimensionality, so we can keep it small for tests.
_VOCAB = (
    "deductible",
    "coinsurance",
    "modifier",
    "duplicate",
    "non-covered",
    "authorization",
    "diagnosis",
    "age",
    "timely",
    "remark",
)


def _embed_concepts(*concepts: str) -> list[float]:
    vec = [0.0] * len(_VOCAB)
    for c in concepts:
        vec[_VOCAB.index(c)] = 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


@dataclass
class _FakeRow:
    id: int
    namespace: str
    source_id: str
    chunk_text: str
    metadata: dict[str, Any]
    embedding: list[float]
    concepts: tuple[str, ...] = field(default_factory=tuple)


# Fixture dataset: ~10 fake CARC/RARC chunks. Each chunk text mirrors what
# the real ingestion would produce so FTS tokenization behaves the same.
FIXTURE_ROWS: list[_FakeRow] = [
    _FakeRow(
        id=1,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-1",
        chunk_text="Code: CARC-1 (also referenced as CO-1, PR-1, CR-1, OA-1, PI-1)\n"
        "Type: Claim Adjustment Reason Code (CARC)\nDescription: Deductible Amount.",
        metadata={"code_type": "CARC", "code": "1"},
        embedding=_embed_concepts("deductible"),
        concepts=("deductible",),
    ),
    _FakeRow(
        id=2,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-2",
        chunk_text="Code: CARC-2 (also referenced as CO-2, PR-2, CR-2, OA-2, PI-2)\n"
        "Type: Claim Adjustment Reason Code (CARC)\nDescription: Coinsurance Amount.",
        metadata={"code_type": "CARC", "code": "2"},
        embedding=_embed_concepts("coinsurance"),
        concepts=("coinsurance",),
    ),
    _FakeRow(
        id=4,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-4",
        chunk_text="Code: CARC-4 (also referenced as CO-4, PR-4, CR-4, OA-4, PI-4)\n"
        "Type: Claim Adjustment Reason Code (CARC)\n"
        "Description: The procedure code is inconsistent with the modifier used.",
        metadata={"code_type": "CARC", "code": "4"},
        embedding=_embed_concepts("modifier"),
        concepts=("modifier",),
    ),
    _FakeRow(
        id=11,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-11",
        chunk_text="Code: CARC-11 (also referenced as CO-11, PR-11, CR-11, OA-11, PI-11)\n"
        "Type: Claim Adjustment Reason Code (CARC)\n"
        "Description: The diagnosis is inconsistent with the procedure.",
        metadata={"code_type": "CARC", "code": "11"},
        embedding=_embed_concepts("diagnosis"),
        concepts=("diagnosis",),
    ),
    _FakeRow(
        id=18,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-18",
        chunk_text="Code: CARC-18 (also referenced as CO-18, PR-18, CR-18, OA-18, PI-18)\n"
        "Type: Claim Adjustment Reason Code (CARC)\nDescription: Exact duplicate claim service.",
        metadata={"code_type": "CARC", "code": "18"},
        embedding=_embed_concepts("duplicate"),
        concepts=("duplicate",),
    ),
    _FakeRow(
        id=29,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-29",
        chunk_text="Code: CARC-29 (also referenced as CO-29, PR-29, CR-29, OA-29, PI-29)\n"
        "Type: Claim Adjustment Reason Code (CARC)\n"
        "Description: The time limit for filing has expired.",
        metadata={"code_type": "CARC", "code": "29"},
        embedding=_embed_concepts("timely"),
        concepts=("timely",),
    ),
    _FakeRow(
        id=96,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-96",
        chunk_text="Code: CARC-96 (also referenced as CO-96, PR-96, CR-96, OA-96, PI-96)\n"
        "Type: Claim Adjustment Reason Code (CARC)\nDescription: Non-covered charges.",
        metadata={"code_type": "CARC", "code": "96"},
        embedding=_embed_concepts("non-covered"),
        concepts=("non-covered",),
    ),
    _FakeRow(
        id=197,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-197",
        chunk_text="Code: CARC-197 (also referenced as CO-197, PR-197, CR-197, OA-197, PI-197)\n"
        "Type: Claim Adjustment Reason Code (CARC)\n"
        "Description: Precertification authorization notification pre-treatment absent.",
        metadata={"code_type": "CARC", "code": "197"},
        embedding=_embed_concepts("authorization"),
        concepts=("authorization",),
    ),
    _FakeRow(
        id=204,
        namespace=CARC_RARC_NAMESPACE,
        source_id="CARC-204",
        chunk_text="Code: CARC-204 (also referenced as CO-204, PR-204, CR-204, OA-204, PI-204)\n"
        "Type: Claim Adjustment Reason Code (CARC)\n"
        "Description: This service is not covered under the patient's current benefit plan.",
        metadata={"code_type": "CARC", "code": "204"},
        embedding=_embed_concepts("non-covered"),
        concepts=("non-covered",),
    ),
    _FakeRow(
        id=115,
        namespace=CARC_RARC_NAMESPACE,
        source_id="RARC-N115",
        chunk_text="Code: RARC-N115 (N115)\nType: Remittance Advice Remark Code (RARC)\n"
        "Description: This decision was based on a Local Coverage Determination.",
        metadata={"code_type": "RARC", "code": "N115"},
        embedding=_embed_concepts("remark"),
        concepts=("remark",),
    ),
]


# ---------------------------------------------------------------------
# Fake gateway: maps each query string to a synthetic concept vector.
# ---------------------------------------------------------------------


_QUERY_CONCEPTS: dict[str, tuple[str, ...]] = {
    "claim denied because of missing modifier": ("modifier",),
    "deductible owed by patient": ("deductible",),
    "service not covered by the plan": ("non-covered",),
    "prior authorization not obtained": ("authorization",),
    "diagnosis does not match the procedure": ("diagnosis",),
    "claim filed too late": ("timely",),
    "duplicate claim": ("duplicate",),
    "CO-4": (),  # No semantic signal — leans on FTS.
}


class FakeGateway:
    """LLMGateway-compatible stub returning deterministic embeddings."""

    async def embed(self, texts: list[str], model: str = "text-embedding-3-small") -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            concepts = _QUERY_CONCEPTS.get(t)
            if concepts is None:
                # Fall back to keyword scan on the chunk text — works for
                # ingestion-time embedding calls where the input *is* a chunk.
                lowered = t.lower()
                concepts = tuple(c for c in _VOCAB if c in lowered)
            out.append(_embed_concepts(*concepts) if concepts else [0.0] * len(_VOCAB))
        return out


# ---------------------------------------------------------------------
# Fake engine: parses the retriever's two SQL strings and runs them in Python.
# ---------------------------------------------------------------------


class _FakeResultRow:
    def __init__(self, mapping: dict[str, Any]) -> None:
        self._mapping = mapping


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def __iter__(self):
        return iter(_FakeResultRow(r) for r in self._rows)


def _cosine_distance(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return 1.0 - dot / (na * nb)


def _parse_vector_literal(s: str) -> list[float]:
    return [float(x) for x in s.strip("[]").split(",") if x]


_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


def _tokenize(text: str) -> set[str]:
    """Cheap approximation of plainto_tsquery('english', ...) tokenization.

    Real FTS lowercases, splits on punctuation, and also yields the parts
    of hyphenated tokens. We need the same so 'CO-4' matches a chunk that
    literally contains 'CO-4'.
    """
    tokens: set[str] = set()
    for tok in _TOKEN_RE.findall(text.lower()):
        tokens.add(tok)
        if "-" in tok:
            tokens.update(tok.split("-"))
    return tokens


def _fts_rank(query: str, chunk: str) -> float:
    q_tokens = _tokenize(query)
    c_tokens = _tokenize(chunk)
    if not q_tokens:
        return 0.0
    matched = q_tokens & c_tokens
    if len(matched) < len(q_tokens):
        return 0.0  # plainto_tsquery requires all terms (AND semantics)
    # Weight by inverse chunk length, like ts_rank.
    return len(matched) / (math.log(1 + len(c_tokens)) or 1.0)


class _FakeConn:
    def __init__(self, rows: list[_FakeRow]) -> None:
        self._rows = rows

    async def __aenter__(self) -> "_FakeConn":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None

    async def execute(self, stmt: Any, params: dict[str, Any]) -> _FakeResult:
        sql = str(stmt)
        ns = params["ns"]
        candidates = [r for r in self._rows if r.namespace == ns]

        # Honor metadata->>'k' = :flt_k filters.
        for key, val in params.items():
            if not key.startswith("flt_"):
                continue
            meta_key = key[len("flt_") :]
            candidates = [r for r in candidates if str(r.metadata.get(meta_key)) == val]

        if "embedding <=>" in sql:
            target = _parse_vector_literal(params["emb"])
            ranked = sorted(candidates, key=lambda r: _cosine_distance(r.embedding, target))
        elif "ts_rank" in sql:
            ranked = sorted(
                (r for r in candidates if _fts_rank(params["q"], r.chunk_text) > 0),
                key=lambda r: -_fts_rank(params["q"], r.chunk_text),
            )
        else:
            raise AssertionError(f"unexpected SQL: {sql!r}")

        rows = [
            {
                "id": r.id,
                "namespace": r.namespace,
                "source_id": r.source_id,
                "chunk_text": r.chunk_text,
                "metadata": r.metadata,
            }
            for r in ranked[: params["limit"]]
        ]
        return _FakeResult(rows)


class FakeEngine:
    def __init__(self, rows: list[_FakeRow]) -> None:
        self._rows = rows

    def connect(self) -> _FakeConn:
        return _FakeConn(self._rows)


@pytest_asyncio.fixture
async def hybrid_retriever() -> AsyncIterator[HybridRetriever]:
    engine = FakeEngine(FIXTURE_ROWS)
    gateway = FakeGateway()
    yield HybridRetriever(gateway, engine)  # type: ignore[arg-type]
