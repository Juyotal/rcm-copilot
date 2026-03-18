"""Denial Decoder service.

Orchestrates one round-trip for the explain endpoint:

    request -> build retrieval query -> HybridRetriever.search ->
    render Jinja prompt -> LLMGateway.complete(response_format="json") ->
    json.loads -> validate via LLMDenialPayload -> assemble response

Confidence is hard-coded to "high" in this commit; the next commit
derives it from retrieval signals. Keeping that change isolated makes
it easy to reason about the confidence heuristic on its own.
"""

from __future__ import annotations

import json

import structlog
from pydantic import ValidationError

from app.llm.gateway import LLMGateway, LLMUnavailableError
from app.llm.prompts import render_prompt
from app.llm.retrievers.hybrid_retriever import HybridRetriever
from app.llm.retrievers.types import CARC_RARC_NAMESPACE, RetrievedChunk
from app.services.denial_schemas import (
    Confidence,
    DenialExplainRequest,
    DenialExplainResponse,
    LLMDenialPayload,
    LLMMetadata,
    Source,
)

log = structlog.get_logger(__name__)

# Cap excerpt length so the API response stays light. Full chunks are
# preserved in the prompt itself; the excerpt is purely for the UI.
_EXCERPT_MAX_CHARS = 400

# Retrieval hyperparameters. 6 chunks comfortably covers the primary
# CARC plus an optional RARC and a couple of payer-neutral remarks.
_TOP_K = 6

_DENIAL_MODEL = "claude-sonnet-4-6"
_DENIAL_MAX_TOKENS = 1500
# Low temperature: appeal letters and code explanations should be
# repeatable for the same denial. We're not optimizing for creativity.
_DENIAL_TEMPERATURE = 0.1


def _normalize_code(code: str) -> str:
    """Reduce 'CO-4', 'CARC-4', 'co 4' to bare '4'; leave RARC like 'N519' alone.

    The ingestion stores `metadata['code']` as the bare CARC number
    ('4') or the full RARC identifier ('N519'). Group-code prefixes
    (CO/PR/CR/OA/PI) and the CARC-/RARC- envelope are stripped so we
    can match whatever style the biller typed; the alphabetic prefix
    on RARCs is part of the code itself and stays.
    """
    s = "".join(ch for ch in code.upper() if not ch.isspace())
    for prefix in ("CARC-", "RARC-", "CO-", "PR-", "CR-", "OA-", "PI-"):
        if s.startswith(prefix):
            return s[len(prefix) :]
    return s


def _code_matches(chunk: RetrievedChunk, code: str) -> bool:
    """True when the chunk's metadata code matches the user's code."""
    target = _normalize_code(code)
    if not target:
        return False
    chunk_code = str(chunk.metadata.get("code", "")).strip().upper()
    return bool(chunk_code) and target == chunk_code


class DenialServiceError(Exception):
    """Service-level failure that the API layer should translate to 5xx."""


class MalformedLLMOutputError(DenialServiceError):
    """LLM returned text that did not parse as the expected JSON shape."""


class DenialService:
    def __init__(self, retriever: HybridRetriever, gateway: LLMGateway) -> None:
        self._retriever = retriever
        self._gateway = gateway

    async def explain(
        self,
        request: DenialExplainRequest,
        *,
        user_id: str | None = None,
    ) -> DenialExplainResponse:
        retrieved = await self._retrieve(request)
        prompt = render_prompt(
            "denial_explain",
            carc_code=request.carc_code,
            rarc_code=request.rarc_code,
            payer=request.payer,
            claim_context=request.claim_context,
            retrieved=retrieved,
        )

        try:
            llm_response = await self._gateway.complete(
                prompt,
                model=_DENIAL_MODEL,
                max_tokens=_DENIAL_MAX_TOKENS,
                temperature=_DENIAL_TEMPERATURE,
                response_format="json",
                user_id=user_id,
            )
        except LLMUnavailableError as exc:
            log.error("denials.llm_unavailable", error=str(exc))
            raise

        payload = self._parse_payload(llm_response.content)
        sources = self._build_sources(retrieved, payload.cited_codes)
        confidence = self._derive_confidence(request, retrieved)

        log.info(
            "denials.explain.complete",
            carc_code=request.carc_code,
            rarc_code=request.rarc_code,
            retrieved=len(retrieved),
            sources_returned=len(sources),
            confidence=confidence,
            cache_hit=llm_response.cache_hit,
        )

        return DenialExplainResponse(
            explanation=payload.explanation,
            root_cause=payload.root_cause,
            next_steps=payload.next_steps,
            appeal_letter_draft=payload.appeal_letter_draft,
            confidence=confidence,
            sources=sources,
            llm_metadata=LLMMetadata(
                model=llm_response.model,
                cost_cents=llm_response.cost_cents,
                latency_ms=llm_response.latency_ms,
                cache_hit=llm_response.cache_hit,
            ),
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    async def _retrieve(self, request: DenialExplainRequest) -> list[RetrievedChunk]:
        # The retrieval query is a natural-language sentence rather than
        # just the bare code so the vector leg has something to embed.
        # The FTS leg still anchors on the literal code tokens (e.g.
        # "CO-4") because they survive tokenization unchanged.
        parts: list[str] = [request.carc_code]
        if request.rarc_code:
            parts.append(request.rarc_code)
        if request.claim_context:
            parts.append(request.claim_context)
        query = " ".join(parts)
        return await self._retriever.search(
            query=query, namespace=CARC_RARC_NAMESPACE, top_k=_TOP_K
        )

    @staticmethod
    def _parse_payload(content: str) -> LLMDenialPayload:
        # response_format="json" should give us valid JSON, but providers
        # occasionally wrap it in ```json fences or trailing prose. Strip
        # an optional fence; anything weirder is treated as malformed.
        stripped = content.strip()
        if stripped.startswith("```"):
            stripped = stripped.strip("`")
            if stripped.lower().startswith("json"):
                stripped = stripped[4:]
            stripped = stripped.strip()

        try:
            data = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise MalformedLLMOutputError(
                f"LLM output was not valid JSON: {exc.msg}"
            ) from exc

        try:
            return LLMDenialPayload.model_validate(data)
        except ValidationError as exc:
            raise MalformedLLMOutputError(
                f"LLM JSON did not match schema: {exc.errors()[0]['msg']}"
            ) from exc

    @staticmethod
    def _derive_confidence(
        request: DenialExplainRequest, retrieved: list[RetrievedChunk]
    ) -> Confidence:
        """Derive confidence from retrieval signals, not LLM self-report.

        LLMs are notoriously bad at calibrated self-assessment, so we
        ignore anything the model says about confidence and instead grade
        it on whether retrieval actually surfaced the user's codes:

          high   — exact match for the CARC code AND at least one other
                   supporting chunk (the optional RARC, or a second
                   semantically related code).
          medium — exact match for the CARC code, nothing else.
          low    — no exact match for the CARC code (likely a typo, a
                   newly-introduced code, or something not in the KB).

        "Exact match" is generous about CARC vs CO/PR/CR/OA/PI prefixes:
        the ingestion stores the bare number in metadata["code"], and the
        chunk text lists all group-code variants, so we look in both
        places.
        """
        if not retrieved:
            return "low"

        carc_matched = any(
            _code_matches(chunk, request.carc_code) for chunk in retrieved
        )
        if not carc_matched:
            return "low"

        # Any additional supporting chunk bumps us to high — either the
        # RARC the user asked about, or a second retrieved chunk that
        # isn't a duplicate of the primary CARC source.
        primary_source_ids = {
            chunk.source_id
            for chunk in retrieved
            if _code_matches(chunk, request.carc_code)
        }
        has_secondary = any(
            chunk.source_id not in primary_source_ids for chunk in retrieved
        )
        return "high" if has_secondary else "medium"

    @staticmethod
    def _build_sources(
        retrieved: list[RetrievedChunk], cited_codes: list[str]
    ) -> list[Source]:
        # Echo back only the chunks the LLM actually claims to have used,
        # so the UI's "Sources" panel matches the explanation. If the LLM
        # cites a code we didn't retrieve, drop it silently — that's a
        # hallucinated cite and shouldn't pollute the response.
        cited = {c.strip().upper() for c in cited_codes if c}
        if not cited:
            return []
        kept: list[Source] = []
        seen: set[str] = set()
        for chunk in retrieved:
            sid = chunk.source_id.upper()
            if sid in seen:
                continue
            if sid in cited:
                excerpt = chunk.chunk_text.strip()
                if len(excerpt) > _EXCERPT_MAX_CHARS:
                    excerpt = excerpt[: _EXCERPT_MAX_CHARS - 1].rstrip() + "…"
                kept.append(Source(code=chunk.source_id, excerpt=excerpt))
                seen.add(sid)
        return kept
