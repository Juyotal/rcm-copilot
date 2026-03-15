"""Shared types and namespace constants for the RAG retrievers."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

# Knowledge base namespaces. Kept as module-level constants so service code
# never has to remember the magic string. Only carc_rarc is populated at
# MVP; the other two are reserved for later ingestion work.
CARC_RARC_NAMESPACE = "carc_rarc"
PAYER_POLICY_NAMESPACE = "payer_policy"
CMS_LCD_NAMESPACE = "cms_lcd"


class RetrievedChunk(BaseModel):
    """A single result row from a retriever.

    `score` is the retriever's own composite score (RRF for HybridRetriever),
    not a raw vector similarity — callers should treat it as opaque and only
    compare scores produced by the same retriever in the same call.
    """

    id: int
    namespace: str
    source_id: str
    chunk_text: str
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)
