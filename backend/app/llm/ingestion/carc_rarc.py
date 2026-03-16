"""CARC/RARC ingestion — fetch, chunk, embed, upsert.

X12 publishes the canonical lists on their WPC reference site, but the
page is dynamic and historically brittle to scrape. The flow is:

  1. Try the configured remote URL (if any) with a short timeout.
  2. On any failure (HTTP error, parse error, no URL set), fall back to
     the seed CSV bundled at scripts/data/carc_rarc_seed.csv.

Chunking is one chunk per code — the spec says don't over-engineer.
Each chunk text embeds enough surface forms ("CO-4", "PR-4", "CARC 4")
that the FTS leg of the hybrid retriever can match all of them.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.llm.gateway import LLMGateway
from app.llm.retrievers.types import CARC_RARC_NAMESPACE

log = structlog.get_logger(__name__)

CodeType = Literal["CARC", "RARC"]

# Group codes a CARC value typically appears with on an 835. Listed in
# every chunk so FTS matches queries like "CO-4" or "PR-204" even though
# the canonical source_id is just "CARC-4" / "CARC-204".
_GROUP_CODES = ("CO", "PR", "CR", "OA", "PI")

DEFAULT_SEED_PATH = Path(__file__).resolve().parents[3] / "scripts" / "data" / "carc_rarc_seed.csv"


@dataclass(frozen=True)
class CarcRarcCode:
    code_type: CodeType
    code: str
    description: str

    @property
    def source_id(self) -> str:
        return f"{self.code_type}-{self.code}"


# ---------------------------------------------------------------------
# Fetch / parse
# ---------------------------------------------------------------------


async def fetch_carc_rarc_codes(
    *,
    remote_url: str | None = None,
    seed_path: Path = DEFAULT_SEED_PATH,
    http_timeout_seconds: float = 10.0,
) -> list[CarcRarcCode]:
    """Return the full code list, preferring the remote source.

    Degrades to the bundled CSV on any network or parse failure so the
    ingestion script always has something to upsert.
    """
    if remote_url:
        try:
            async with httpx.AsyncClient(timeout=http_timeout_seconds) as client:
                response = await client.get(remote_url)
                response.raise_for_status()
                codes = list(_parse_csv(response.text))
                log.info("ingest.carc_rarc.fetched_remote", count=len(codes), url=remote_url)
                return codes
        except (httpx.HTTPError, ValueError) as exc:
            log.warning(
                "ingest.carc_rarc.remote_failed_falling_back",
                url=remote_url,
                error=str(exc),
            )

    codes = load_codes_from_csv(seed_path)
    log.info("ingest.carc_rarc.loaded_seed", count=len(codes), path=str(seed_path))
    return codes


def load_codes_from_csv(path: Path) -> list[CarcRarcCode]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(_parse_csv(fh.read()))


def _parse_csv(raw: str) -> list[CarcRarcCode]:
    reader = csv.DictReader(io.StringIO(raw))
    required = {"code_type", "code", "description"}
    if reader.fieldnames is None or not required.issubset(reader.fieldnames):
        raise ValueError(f"CSV missing required columns; got {reader.fieldnames!r}")

    codes: list[CarcRarcCode] = []
    for row in reader:
        code_type = row["code_type"].strip().upper()
        if code_type not in ("CARC", "RARC"):
            raise ValueError(f"unknown code_type: {code_type!r}")
        codes.append(
            CarcRarcCode(
                code_type=code_type,  # type: ignore[arg-type]
                code=row["code"].strip(),
                description=row["description"].strip(),
            )
        )
    return codes


# ---------------------------------------------------------------------
# Chunk formatting
# ---------------------------------------------------------------------


def format_chunk_text(code: CarcRarcCode) -> str:
    """Render the chunk that gets embedded and FTS-indexed.

    Includes group-code aliases (CO-4, PR-4, ...) explicitly so the FTS
    leg matches the way denials are actually written on 835s and in
    user queries — pgvector handles the semantic side.
    """
    if code.code_type == "CARC":
        aliases = ", ".join(f"{g}-{code.code}" for g in _GROUP_CODES)
        header = (
            f"Code: CARC-{code.code} (also referenced as {aliases})\n"
            f"Type: Claim Adjustment Reason Code (CARC)\n"
        )
    else:
        header = (
            f"Code: RARC-{code.code} ({code.code})\n"
            f"Type: Remittance Advice Remark Code (RARC)\n"
        )
    return f"{header}Description: {code.description}"


# ---------------------------------------------------------------------
# Upsert
# ---------------------------------------------------------------------


_UPSERT_SQL = text(
    """
    INSERT INTO knowledge_chunks (namespace, source_id, chunk_text, embedding, metadata)
    VALUES (:ns, :sid, :chunk, CAST(:emb AS vector), CAST(:meta AS jsonb))
    ON CONFLICT (namespace, source_id) DO UPDATE
    SET chunk_text = EXCLUDED.chunk_text,
        embedding  = EXCLUDED.embedding,
        metadata   = EXCLUDED.metadata
    """
)


def _format_vector(embedding: list[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in embedding) + "]"


async def ingest_carc_rarc(
    *,
    gateway: LLMGateway,
    engine: AsyncEngine,
    codes: list[CarcRarcCode],
    batch_size: int = 64,
) -> int:
    """Embed and upsert every code under the carc_rarc namespace.

    Idempotent: ON CONFLICT (namespace, source_id) DO UPDATE means
    re-running refreshes embeddings without creating duplicate rows.
    Returns the number of rows upserted.
    """
    import json

    rows = 0
    for start in range(0, len(codes), batch_size):
        batch = codes[start : start + batch_size]
        chunks = [format_chunk_text(c) for c in batch]
        embeddings = await gateway.embed(chunks)

        params = [
            {
                "ns": CARC_RARC_NAMESPACE,
                "sid": c.source_id,
                "chunk": chunk,
                "emb": _format_vector(emb),
                "meta": json.dumps({"code_type": c.code_type, "code": c.code}),
            }
            for c, chunk, emb in zip(batch, chunks, embeddings, strict=True)
        ]

        async with engine.begin() as conn:
            await conn.execute(_UPSERT_SQL, params)

        rows += len(batch)
        log.info("ingest.carc_rarc.batch", batch_size=len(batch), total_upserted=rows)

    return rows
