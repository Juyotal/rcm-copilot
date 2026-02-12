-- Schema for the RCM Copilot backend.
-- Apply with: psql "$DATABASE_URL" -f app/db/schema.sql

CREATE TABLE IF NOT EXISTS llm_calls (
    id            BIGSERIAL PRIMARY KEY,
    user_id       TEXT,
    prompt_hash   TEXT        NOT NULL,
    model         TEXT        NOT NULL,
    provider      TEXT        NOT NULL,
    prompt_tokens INTEGER     NOT NULL,
    completion_tokens INTEGER NOT NULL,
    cost_cents    NUMERIC(12, 4) NOT NULL,
    latency_ms    INTEGER     NOT NULL,
    cache_hit     BOOLEAN     NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS llm_calls_user_id_created_at_idx
    ON llm_calls (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS llm_calls_model_created_at_idx
    ON llm_calls (model, created_at DESC);
