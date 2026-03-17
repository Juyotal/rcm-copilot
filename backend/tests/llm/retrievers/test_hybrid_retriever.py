"""End-to-end tests for HybridRetriever against the in-memory fake DB.

Asserts the two behaviors the spec explicitly calls out:
  - "exact code match ('CO-4') returns the right chunk"
  - "semantic query ('claim denied because of missing modifier')
     retrieves relevant chunks"
"""

from __future__ import annotations

import pytest

from app.llm.retrievers.hybrid_retriever import HybridRetriever
from app.llm.retrievers.types import CARC_RARC_NAMESPACE


async def test_exact_code_match_returns_correct_chunk(
    hybrid_retriever: HybridRetriever,
) -> None:
    results = await hybrid_retriever.search(
        query="CO-4", namespace=CARC_RARC_NAMESPACE, top_k=5
    )

    assert results, "expected at least one result"
    # FTS leg pinpoints CARC-4 because 'CO-4' is the only chunk that
    # tokenizes to the exact bigram. Hybrid ranking should keep it first.
    assert results[0].source_id == "CARC-4"
    assert "CO-4" in results[0].chunk_text


async def test_semantic_query_retrieves_modifier_chunk(
    hybrid_retriever: HybridRetriever,
) -> None:
    results = await hybrid_retriever.search(
        query="claim denied because of missing modifier",
        namespace=CARC_RARC_NAMESPACE,
        top_k=5,
    )

    assert results
    # The query has no literal "CO-4" but the vector leg embeds the
    # "modifier" concept; CARC-4 should surface near the top.
    top_source_ids = [r.source_id for r in results]
    assert "CARC-4" in top_source_ids
    assert top_source_ids[0] == "CARC-4"


async def test_returns_empty_for_blank_query(hybrid_retriever: HybridRetriever) -> None:
    assert await hybrid_retriever.search(query="   ", namespace=CARC_RARC_NAMESPACE) == []


async def test_top_k_caps_results(hybrid_retriever: HybridRetriever) -> None:
    results = await hybrid_retriever.search(
        query="claim denied because of missing modifier",
        namespace=CARC_RARC_NAMESPACE,
        top_k=2,
    )
    assert len(results) <= 2


async def test_metadata_filter_scopes_results(hybrid_retriever: HybridRetriever) -> None:
    results = await hybrid_retriever.search(
        query="service not covered by the plan",
        namespace=CARC_RARC_NAMESPACE,
        filters={"code_type": "RARC"},
        top_k=5,
    )
    # Filter should prune CARC rows even when they semantically dominate.
    assert all(r.metadata["code_type"] == "RARC" for r in results)


async def test_rrf_score_is_monotonically_non_increasing(
    hybrid_retriever: HybridRetriever,
) -> None:
    results = await hybrid_retriever.search(
        query="claim denied because of missing modifier",
        namespace=CARC_RARC_NAMESPACE,
        top_k=5,
    )
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.parametrize(
    "query,expected_source_id",
    [
        ("deductible owed by patient", "CARC-1"),
        ("prior authorization not obtained", "CARC-197"),
        ("diagnosis does not match the procedure", "CARC-11"),
        ("claim filed too late", "CARC-29"),
        ("duplicate claim", "CARC-18"),
    ],
)
async def test_semantic_routing_to_expected_code(
    hybrid_retriever: HybridRetriever, query: str, expected_source_id: str
) -> None:
    results = await hybrid_retriever.search(
        query=query, namespace=CARC_RARC_NAMESPACE, top_k=3
    )
    assert results[0].source_id == expected_source_id
