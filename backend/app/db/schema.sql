-- Schema for the RCM Copilot backend.
-- Apply with: psql "$DATABASE_URL" -f app/db/schema.sql
--
-- This file is a convenience snapshot. Migrations under
-- app/db/migrations/ are authoritative.

CREATE TABLE IF NOT EXISTS organizations (
    id                  BIGSERIAL PRIMARY KEY,
    name                TEXT        NOT NULL,
    plan                TEXT        NOT NULL DEFAULT 'free'
                                    CHECK (plan IN ('free', 'starter', 'pro')),
    stripe_customer_id  TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS organizations_stripe_customer_id_key
    ON organizations (stripe_customer_id)
    WHERE stripe_customer_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS users (
    id              BIGSERIAL PRIMARY KEY,
    clerk_user_id   TEXT        NOT NULL UNIQUE,
    email           TEXT        NOT NULL,
    organization_id BIGINT      NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS users_organization_id_idx
    ON users (organization_id);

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
