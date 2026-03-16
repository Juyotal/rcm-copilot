"""Pure-Python tests for the RRF fusion + helpers. No DB needed."""

from __future__ import annotations

import pytest

from app.llm.retrievers.hybrid_retriever import (
    RRF_K,
    _build_metadata_filter,
    _format_vector,
    reciprocal_rank_fusion,
)


def test_rrf_ranks_overlap_above_either_alone() -> None:
    # Doc 1 appears top-1 in both rankings; doc 2 only in one. The overlap
    # is what RRF is supposed to reward.
    scores = reciprocal_rank_fusion([[1, 2, 3], [1, 4, 5]])
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    assert ranked[0][0] == 1
    assert scores[1] == pytest.approx(2 / (RRF_K + 1))
    # 2 and 4 share rank 2 in their respective rankings — same score.
    assert scores[2] == pytest.approx(1 / (RRF_K + 2))
    assert scores[4] == pytest.approx(1 / (RRF_K + 2))


def test_rrf_handles_empty_rankings() -> None:
    assert reciprocal_rank_fusion([]) == {}
    assert reciprocal_rank_fusion([[], []]) == {}


def test_rrf_single_leg_passthrough() -> None:
    scores = reciprocal_rank_fusion([[10, 20, 30]])
    # Strictly decreasing — first rank gets highest contribution.
    assert scores[10] > scores[20] > scores[30]


def test_format_vector_matches_pgvector_text_form() -> None:
    assert _format_vector([0.1, 0.2, 0.3]).startswith("[")
    assert _format_vector([0.1, 0.2, 0.3]).endswith("]")
    # Comma-separated, no spaces — pgvector tolerates both but we render compactly.
    assert "," in _format_vector([1.0, 2.0])
    assert " " not in _format_vector([1.0, 2.0])


def test_metadata_filter_builds_parameterized_clause() -> None:
    clause, params = _build_metadata_filter({"code_type": "CARC"})
    assert clause == " AND metadata->>'code_type' = :flt_code_type"
    assert params == {"flt_code_type": "CARC"}


def test_metadata_filter_rejects_unsafe_keys() -> None:
    # Anything that survives interpolation into raw SQL must be alnum/underscore.
    with pytest.raises(ValueError):
        _build_metadata_filter({"code_type; DROP TABLE knowledge_chunks;--": "x"})


def test_metadata_filter_empty_returns_blank() -> None:
    clause, params = _build_metadata_filter(None)
    assert clause == ""
    assert params == {}
