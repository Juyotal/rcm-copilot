"""Hybrid retriever — pgvector cosine + Postgres FTS, merged with RRF.

The retriever runs two queries in parallel-ish (sequential awaits, but
both touch Postgres so the bottleneck is the round-trip, not Python):

  1. Vector search via `embedding <=> :q` (cosine distance) on the HNSW
     index. Catches semantic matches like "missing modifier" → CO-4.
  2. Full-text search via `to_tsvector('english', chunk_text) @@
     plainto_tsquery(...)` ranked by `ts_rank`. Catches exact-code
     matches like "CO-4" that semantic search can be flaky on.

Results are fused with Reciprocal Rank Fusion. No external reranker —
the spec is explicit that we ship without one for now.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.llm.gateway import LLMGateway
from app.llm.retrievers.types import RetrievedChunk

log = structlog.get_logger(__name__)

# RRF's standard k=60 from Cormack et al. 2009. Dampens the contribution
# of lower-ranked items so the top-1 of each list dominates the fusion.
RRF_K = 60

# How many candidates each leg pulls before fusion. Bigger = better recall
# at the merge step, but more bytes over the wire. 4*top_k floored at 20
# is enough for top_k <= 10 and cheap at this scale.
_CANDIDATE_MULTIPLIER = 4
_MIN_CANDIDATES = 20


def _format_vector(embedding: list[float]) -> str:
    """Render a vector for the `CAST(:p AS vector)` pattern.

    pgvector accepts the text form `[0.1,0.2,...]`. We render it once
    here so the SQL stays parameterized and we don't need the pgvector
    Python package as a runtime dep.
    """
    return "[" + ",".join(repr(float(x)) for x in embedding) + "]"


def reciprocal_rank_fusion(
    rankings: Iterable[list[int]], *, k: int = RRF_K
) -> dict[int, float]:
    """Score every doc id seen in any ranking by sum of 1 / (k + rank).

    Exposed at module scope so tests can hit it directly.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return scores


def _build_metadata_filter(
    filters: Mapping[str, Any] | None,
) -> tuple[str, dict[str, str]]:
    """Translate a flat dict into ` AND metadata->>'k' = :flt_k` clauses.

    Keys are validated against a strict allowlist (alnum + underscore)
    because they're interpolated into the SQL string — values stay bound.
    """
    if not filters:
        return "", {}

    clauses: list[str] = []
    params: dict[str, str] = {}
    for key, value in filters.items():
        if not key.replace("_", "").isalnum():
            raise ValueError(f"invalid filter key: {key!r}")
        bind = f"flt_{key}"
        clauses.append(f"metadata->>'{key}' = :{bind}")
        params[bind] = str(value)
    return " AND " + " AND ".join(clauses), params


class HybridRetriever:
    """Hybrid (vector + FTS) retriever scoped to a single namespace per call."""

    def __init__(self, gateway: LLMGateway, engine: AsyncEngine) -> None:
        self._gateway = gateway
        self._engine = engine

    async def search(
        self,
        query: str,
        namespace: str,
        filters: dict[str, Any] | None = None,
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        if not query.strip():
            return []

        candidates = max(top_k * _CANDIDATE_MULTIPLIER, _MIN_CANDIDATES)
        vector_rows = await self._vector_search(query, namespace, filters, candidates)
        fts_rows = await self._fts_search(query, namespace, filters, candidates)

        by_id: dict[int, RetrievedChunk] = {}
        for row in (*vector_rows, *fts_rows):
            doc_id = row["id"]
            if doc_id not in by_id:
                by_id[doc_id] = RetrievedChunk(
                    id=doc_id,
                    namespace=row["namespace"],
                    source_id=row["source_id"],
                    chunk_text=row["chunk_text"],
                    score=0.0,
                    metadata=row.get("metadata") or {},
                )

        rrf = reciprocal_rank_fusion(
            [[r["id"] for r in vector_rows], [r["id"] for r in fts_rows]]
        )
        ranked = sorted(rrf.items(), key=lambda kv: kv[1], reverse=True)[:top_k]

        log.info(
            "rag.hybrid_search",
            namespace=namespace,
            query_len=len(query),
            vector_hits=len(vector_rows),
            fts_hits=len(fts_rows),
            returned=len(ranked),
        )

        return [by_id[doc_id].model_copy(update={"score": score}) for doc_id, score in ranked]

    # ------------------------------------------------------------------
    # Legs of the hybrid query
    # ------------------------------------------------------------------

    async def _vector_search(
        self,
        query: str,
        namespace: str,
        filters: dict[str, Any] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        [embedding] = await self._gateway.embed([query])
        vec = _format_vector(embedding)
        filter_sql, filter_params = _build_metadata_filter(filters)

        sql = text(
            f"""
            SELECT id, namespace, source_id, chunk_text, metadata
            FROM knowledge_chunks
            WHERE namespace = :ns
              AND embedding IS NOT NULL
              {filter_sql}
            ORDER BY embedding <=> CAST(:emb AS vector)
            LIMIT :limit
            """
        )
        params: dict[str, Any] = {"ns": namespace, "emb": vec, "limit": limit, **filter_params}
        async with self._engine.connect() as conn:
            result = await conn.execute(sql, params)
            return [dict(row._mapping) for row in result]

    async def _fts_search(
        self,
        query: str,
        namespace: str,
        filters: dict[str, Any] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        filter_sql, filter_params = _build_metadata_filter(filters)

        sql = text(
            f"""
            SELECT id, namespace, source_id, chunk_text, metadata,
                   ts_rank(
                       to_tsvector('english', chunk_text),
                       plainto_tsquery('english', :q)
                   ) AS rank_score
            FROM knowledge_chunks
            WHERE namespace = :ns
              AND to_tsvector('english', chunk_text) @@ plainto_tsquery('english', :q)
              {filter_sql}
            ORDER BY rank_score DESC
            LIMIT :limit
            """
        )
        params: dict[str, Any] = {"ns": namespace, "q": query, "limit": limit, **filter_params}
        async with self._engine.connect() as conn:
            result = await conn.execute(sql, params)
            return [dict(row._mapping) for row in result]
