"""CLI: ingest CARC/RARC codes into the knowledge_chunks table.

Usage (from backend/):
    python -m scripts.ingest_carc_rarc                    # use seed CSV
    python -m scripts.ingest_carc_rarc --url <X12_URL>    # try remote first
    python -m scripts.ingest_carc_rarc --csv path.csv     # explicit CSV

Idempotent — re-running upserts on (namespace, source_id) without
duplicating rows. Embeddings are refreshed every run, which costs a
few cents through the LLM gateway's cache (a clean re-run after the
cache is populated is free).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

import structlog
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
from redis.asyncio import Redis

from app.core.config import settings
from app.db.engine import dispose_engine, get_engine
from app.llm.cache import LLMCache
from app.llm.gateway import LLMGateway
from app.llm.ingestion import (
    fetch_carc_rarc_codes,
    ingest_carc_rarc,
    load_codes_from_csv,
)
from app.llm.ingestion.carc_rarc import DEFAULT_SEED_PATH
from app.llm.providers import AnthropicProvider, OpenAIProvider

log = structlog.get_logger(__name__)


def _build_gateway() -> tuple[LLMGateway, Redis]:
    """Wire the production gateway. Mirrors what the FastAPI app would do."""
    redis = Redis.from_url(settings.redis_url)
    cache = LLMCache(redis)

    anthropic_client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    openai_client = AsyncOpenAI(api_key=settings.openai_api_key)

    gateway = LLMGateway(
        primary=AnthropicProvider(api_key=settings.anthropic_api_key, client=anthropic_client),
        embedder=OpenAIProvider(api_key=settings.openai_api_key, client=openai_client),
        cache=cache,
        engine=get_engine(),
        request_timeout_seconds=settings.llm_request_timeout_seconds,
        default_cache_ttl_seconds=settings.llm_cache_default_ttl_seconds,
    )
    return gateway, redis


async def _run(args: argparse.Namespace) -> int:
    if args.csv:
        codes = load_codes_from_csv(Path(args.csv))
        log.info("ingest.cli.loaded_csv", path=args.csv, count=len(codes))
    else:
        codes = await fetch_carc_rarc_codes(
            remote_url=args.url,
            seed_path=Path(args.seed) if args.seed else DEFAULT_SEED_PATH,
        )

    if not codes:
        log.error("ingest.cli.no_codes")
        return 1

    gateway, redis = _build_gateway()
    try:
        upserted = await ingest_carc_rarc(
            gateway=gateway,
            engine=get_engine(),
            codes=codes,
            batch_size=args.batch_size,
        )
        log.info("ingest.cli.done", upserted=upserted)
        return 0
    finally:
        await redis.aclose()
        await dispose_engine()


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest CARC/RARC codes into pgvector.")
    parser.add_argument(
        "--url",
        default=None,
        help="Remote CSV URL to fetch from. Falls back to the seed CSV on any failure.",
    )
    parser.add_argument(
        "--csv",
        default=None,
        help="Skip the fetcher entirely and load codes from this local CSV path.",
    )
    parser.add_argument(
        "--seed",
        default=None,
        help="Override the bundled seed CSV path (used only when --csv is not set).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=64,
        help="How many codes to embed per gateway round trip.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
