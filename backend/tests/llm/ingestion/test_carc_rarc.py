"""Unit tests for the CARC/RARC ingestion helpers (no DB / network)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.llm.ingestion.carc_rarc import (
    CarcRarcCode,
    fetch_carc_rarc_codes,
    format_chunk_text,
    load_codes_from_csv,
)


def _write_csv(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "codes.csv"
    path.write_text(body, encoding="utf-8")
    return path


def test_load_codes_from_csv_parses_carc_and_rarc(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "code_type,code,description\n"
        "CARC,4,The procedure code is inconsistent with the modifier used.\n"
        "RARC,N4,Missing/incomplete/invalid prior insurance carrier EOB.\n",
    )
    codes = load_codes_from_csv(path)
    assert codes == [
        CarcRarcCode("CARC", "4", "The procedure code is inconsistent with the modifier used."),
        CarcRarcCode("RARC", "N4", "Missing/incomplete/invalid prior insurance carrier EOB."),
    ]


def test_load_codes_rejects_unknown_type(tmp_path: Path) -> None:
    path = _write_csv(tmp_path, "code_type,code,description\nWAT,1,Nope\n")
    with pytest.raises(ValueError, match="unknown code_type"):
        load_codes_from_csv(path)


def test_load_codes_rejects_missing_columns(tmp_path: Path) -> None:
    path = _write_csv(tmp_path, "code,description\n4,foo\n")
    with pytest.raises(ValueError, match="missing required columns"):
        load_codes_from_csv(path)


def test_format_chunk_text_includes_group_code_aliases() -> None:
    chunk = format_chunk_text(CarcRarcCode("CARC", "4", "Modifier inconsistent."))
    # FTS needs these literal strings to match queries like "CO-4".
    for alias in ("CO-4", "PR-4", "CR-4", "OA-4", "PI-4", "CARC-4"):
        assert alias in chunk
    assert "Modifier inconsistent." in chunk


def test_format_chunk_text_for_rarc_does_not_include_group_codes() -> None:
    chunk = format_chunk_text(CarcRarcCode("RARC", "N4", "Missing prior EOB."))
    assert "RARC-N4" in chunk
    assert "N4" in chunk
    # Group codes (CO/PR/...) are CARC concepts, not RARC.
    assert "CO-N4" not in chunk


async def test_fetcher_falls_back_to_seed_when_no_url(tmp_path: Path) -> None:
    seed = _write_csv(
        tmp_path,
        "code_type,code,description\nCARC,4,The procedure code is inconsistent with the modifier used.\n",
    )
    codes = await fetch_carc_rarc_codes(remote_url=None, seed_path=seed)
    assert len(codes) == 1
    assert codes[0].source_id == "CARC-4"


async def test_fetcher_falls_back_when_remote_unreachable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Per spec: 'Handle the case where X12's site is unreachable — degrade gracefully.'"""
    import httpx

    seed = _write_csv(
        tmp_path,
        "code_type,code,description\nCARC,4,Modifier issue.\n",
    )

    class _ExplodingClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> "_ExplodingClient":
            return self

        async def __aexit__(self, *exc: object) -> None:
            return None

        async def get(self, url: str) -> httpx.Response:
            raise httpx.ConnectError("name resolution failed", request=httpx.Request("GET", url))

    monkeypatch.setattr("app.llm.ingestion.carc_rarc.httpx.AsyncClient", _ExplodingClient)

    codes = await fetch_carc_rarc_codes(
        remote_url="https://x12.example/codes.csv",
        seed_path=seed,
    )
    assert len(codes) == 1
    assert codes[0].source_id == "CARC-4"
