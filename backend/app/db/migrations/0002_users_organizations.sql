-- Migration 0002 — users + organizations for Clerk-backed auth.
--
-- Apply with:
--   psql "$DATABASE_URL" -f app/db/migrations/0002_users_organizations.sql
--
-- The id columns are surrogate BIGSERIALs; `clerk_user_id` is the
-- external identifier Clerk hands us in the JWT `sub` claim and is the
-- column we look up by on every authenticated request.
--
-- Every user belongs to exactly one organization. Solo signups get a
-- personal org auto-created at JIT-provisioning time; the join is
-- modelled as a NOT NULL FK so downstream code can assume every
-- authenticated user has an org (no nullable plumbing).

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
