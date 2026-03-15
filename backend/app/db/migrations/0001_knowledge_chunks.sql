-- Migration 0001 — knowledge base storage for the RAG pipeline.
--
-- Apply with:
--   psql "$DATABASE_URL" -f app/db/migrations/0001_knowledge_chunks.sql
--
-- The `knowledge_chunks` table backs three namespaces:
--   - carc_rarc      — X12 Claim Adjustment / Remittance Advice codes
--   - payer_policy   — payer-specific prior auth requirements (later)
--   - cms_lcd        — CMS Local Coverage Determinations (later)

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id          BIGSERIAL PRIMARY KEY,
    namespace   TEXT          NOT NULL,
    source_id   TEXT          NOT NULL,
    chunk_text  TEXT          NOT NULL,
    embedding   vector(1536),
    metadata    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    UNIQUE (namespace, source_id)
);

CREATE INDEX IF NOT EXISTS knowledge_chunks_namespace_idx
    ON knowledge_chunks (namespace);

-- HNSW index on cosine distance. m / ef_construction left at defaults
-- (16 / 64) — fine for the <100k-chunk scale we're targeting at MVP.
CREATE INDEX IF NOT EXISTS knowledge_chunks_embedding_hnsw_idx
    ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);

-- GIN index on the english tsvector powers the FTS half of the hybrid
-- retriever. Computed on read via to_tsvector(...) — fine at this scale;
-- if it ever shows up in EXPLAIN we can promote to a generated column.
CREATE INDEX IF NOT EXISTS knowledge_chunks_fts_idx
    ON knowledge_chunks USING gin (to_tsvector('english', chunk_text));
