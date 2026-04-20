# RCM Copilot

AI-powered SaaS for small medical billing teams. The MVP targets three features:

- **Denial Code Decoder** — translate CARC/RARC codes into actionable next steps.
- **Prior Auth Letter Builder** — draft payer-specific prior authorization letters.
- **EOB/835 Analyzer** — parse remittance advice files and surface issues.

This repository is a monorepo with a FastAPI backend and a Next.js 14 frontend,
orchestrated with Docker Compose for local development.

---

## Stack

| Layer           | Tech                                                          |
| --------------- | ------------------------------------------------------------- |
| Backend         | FastAPI, Python 3.11, Pydantic v2, uvicorn (async)            |
| Frontend        | Next.js 14 (App Router), React 18, TypeScript, Tailwind, shadcn/ui |
| Data            | PostgreSQL 16, Redis 7 (wired in compose, no code yet)        |
| Package mgmt    | `uv` (Python), `pnpm` (JS)                                    |
| Lint / format   | `ruff`, `mypy` (Python); `eslint`, `prettier` (JS)            |
| Tests           | `pytest`, `pytest-asyncio` (Python); `vitest` (JS)            |
| Pre-commit      | `pre-commit` framework with shared hooks                      |

---

## Prerequisites

You only need Docker to run the stack. Everything else is installed inside
containers.

- Docker Desktop (or Docker Engine) with Compose v2
- `make` (preinstalled on macOS/Linux)

If you plan to run `pre-commit` or tooling directly on the host:

- Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
- Node 20+ and [`pnpm`](https://pnpm.io/) 9+
- [`pre-commit`](https://pre-commit.com/)

---

## Quick start

```bash
# 1. Copy env templates
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local

# 2. Bring the full stack up (postgres + redis + backend + frontend)
make dev
```

Services will be available at:

| Service   | URL                              |
| --------- | -------------------------------- |
| Frontend  | http://localhost:3000            |
| Backend   | http://localhost:8000            |
| Health    | http://localhost:8000/health     |
| API docs  | http://localhost:8000/docs       |
| Postgres  | `localhost:5432` (user/db: `rcm`, pw: `rcm`) |
| Redis     | `localhost:6379`                 |

Open http://localhost:3000 — the home page pings `GET /health` and displays the
result.

---

## Project structure

```
rcm-copilot/
├── backend/
│   ├── app/
│   │   ├── api/           # FastAPI routers (health, denials)
│   │   ├── auth/          # Clerk JWT verifier + get_current_user dep
│   │   ├── services/      # Business logic (denial decoder, …)
│   │   ├── llm/           # LLM gateway + RAG retrievers + prompts
│   │   ├── db/            # Database layer + migrations
│   │   └── core/          # Cross-cutting config/utilities
│   ├── tests/             # pytest + pytest-asyncio
│   ├── pyproject.toml
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── app/               # Next.js App Router pages + layout
│   ├── components/        # React components (shadcn target dir)
│   ├── lib/               # Client utilities (api.ts, cn helper)
│   ├── package.json
│   ├── Dockerfile
│   ├── components.json    # shadcn CLI config
│   └── .env.local.example
├── docker-compose.yml
├── Makefile
├── .pre-commit-config.yaml
└── .gitignore
```

---

## Make targets

| Target               | What it does                                    |
| -------------------- | ----------------------------------------------- |
| `make dev`           | Start the full stack in the foreground          |
| `make up`            | Same, but detached                              |
| `make down`          | Stop containers (volumes preserved)             |
| `make clean`         | Stop containers and drop volumes                |
| `make logs`          | Tail logs for all services                      |
| `make build`         | Rebuild images                                  |
| `make rebuild`       | Rebuild images without cache                    |
| `make test`          | Run backend and frontend test suites            |
| `make test-backend`  | Run `pytest` in the backend container           |
| `make test-frontend` | Run `vitest` in the frontend container          |
| `make lint`          | Run `ruff`, `mypy`, and `pnpm lint`             |

---

## Backend

The FastAPI app lives in [`backend/app`](backend/app). `app/main.py` wires CORS
middleware and mounts routers from `app/api/`. Settings load from `backend/.env`
via `pydantic-settings`.

Hot reload is on by default — editing files under `backend/app` triggers
`uvicorn --reload` because the directory is bind-mounted into the container.

Run tests once the stack is built:

```bash
make test-backend
```

### Adding a Python dependency

Edit `backend/pyproject.toml` and rebuild the backend image:

```bash
docker compose build backend
```

---

## Frontend

Next.js 14 App Router. `app/page.tsx` is a health-check landing page and
`app/denials/decode/page.tsx` is the Denial Decoder UI (component #4 — see
*Denial Decoder UI* below). `NEXT_PUBLIC_API_URL` points the browser at
`http://localhost:8000` by default.

shadcn/ui is configured (see `components.json`) with hand-rolled primitives
under `components/ui/`. Add another via the CLI when needed:

```bash
docker compose run --rm frontend pnpm dlx shadcn@latest add <component>
```

Hot reload works because `frontend/app`, `frontend/components`, and
`frontend/lib` are bind-mounted.

### Adding a JS dependency

```bash
docker compose run --rm frontend pnpm add <pkg>
docker compose build frontend
```

---

## Pre-commit hooks

Install once on the host:

```bash
pipx install pre-commit    # or: uv tool install pre-commit
pre-commit install
```

Hooks then run on every commit:

- `ruff` + `ruff-format` + `mypy` for `backend/`
- `prettier` + `eslint` for `frontend/`
- whitespace / YAML / merge-conflict checks repo-wide

Run against all files manually:

```bash
pre-commit run --all-files
```

---

## Environment variables

### Backend (`backend/.env`)

| Variable       | Default                        | Purpose                 |
| -------------- | ------------------------------ | ----------------------- |
| `CORS_ORIGINS` | `["http://localhost:3000"]`    | Browser origins allowed |

### Frontend (`frontend/.env.local`)

| Variable              | Default                   | Purpose                                         |
| --------------------- | ------------------------- | ----------------------------------------------- |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000`   | Backend URL used by the browser for API calls   |

---

## Knowledge base & RAG

The RAG pipeline backs the Denial Decoder and Prior Auth features. It stores
chunks in `knowledge_chunks` (pgvector + GIN tsvector) and queries them with
`HybridRetriever` — cosine similarity + Postgres FTS merged via Reciprocal
Rank Fusion. See [`backend/app/llm/retrievers/`](backend/app/llm/retrievers/).

Three namespaces are reserved; only the first is populated at MVP:

| Namespace       | Contents                                    | Status   |
| --------------- | ------------------------------------------- | -------- |
| `carc_rarc`     | X12 Claim Adjustment / Remittance codes     | populated |
| `payer_policy`  | Per-payer prior auth requirements           | later    |
| `cms_lcd`       | CMS Local Coverage Determinations           | later    |

### One-time setup

Apply the pgvector migration after `make dev` has the stack up:

```bash
docker compose exec postgres \
  psql -U rcm -d rcm -f /app/app/db/migrations/0001_knowledge_chunks.sql
```

(The dev `postgres` service uses the `pgvector/pgvector:pg16` image, so the
`vector` extension is available — the migration just enables it and creates
the table + HNSW + FTS indexes.)

### Ingesting CARC/RARC codes

The CLI lives at [`backend/scripts/ingest_carc_rarc.py`](backend/scripts/ingest_carc_rarc.py).
Run it inside the backend container so it picks up the same env vars the API uses:

```bash
# Default: load the bundled seed CSV (30 codes, ships in the repo)
docker compose run --rm backend python -m scripts.ingest_carc_rarc

# Try a remote URL first; fall back to the seed CSV on any failure
docker compose run --rm backend python -m scripts.ingest_carc_rarc \
  --url https://example.com/carc_rarc.csv

# Force a specific local CSV (skips the fetcher entirely)
docker compose run --rm backend python -m scripts.ingest_carc_rarc \
  --csv /app/scripts/data/carc_rarc_seed.csv
```

The ingest is **idempotent** — re-running upserts on `(namespace, source_id)`
and refreshes the embedding. Embeddings flow through the LLM gateway, so a
second run reads from the Redis cache and is effectively free.

CSV format (`code_type` is `CARC` or `RARC`):

```csv
code_type,code,description
CARC,4,The procedure code is inconsistent with the modifier used.
RARC,N4,Missing/incomplete/invalid prior insurance carrier EOB.
```

### Querying

```python
from app.llm.retrievers import HybridRetriever, CARC_RARC_NAMESPACE

retriever = HybridRetriever(gateway, engine)
chunks = await retriever.search(
    query="claim denied because of missing modifier",
    namespace=CARC_RARC_NAMESPACE,
    top_k=5,
)
```

`HybridRetriever.search` accepts an optional `filters` dict that maps top-level
metadata keys to values, e.g. `{"code_type": "CARC"}`.

### Tests

Unit tests cover RRF fusion, CSV parsing, chunk formatting, and graceful
fallback when the remote fetch fails. Integration tests run `HybridRetriever`
end-to-end against an in-memory fake of Postgres (parses the SQL and executes
it in Python over a 10-row fixture). Asserts both exact-code match (`CO-4` →
`CARC-4`) and semantic retrieval (`"missing modifier"` → `CARC-4`).

```bash
make test-backend
```

---

## Denial Decoder API

`POST /api/v1/denials/explain` takes a CARC code (optionally a RARC code,
payer, and free-text claim context) and returns a plain-English explanation,
the likely root cause, concrete next steps, and a draft first-level appeal
letter. The response also includes the sources the explanation was grounded
in and an LLM-cost/latency breakdown.

The endpoint is rate-limited at **30 req/min per IP** (keyed on the client
address until auth lands in component #5).

### Request

```json
{
  "carc_code":     "CO-4",
  "rarc_code":     "N519",
  "payer":         "Aetna",
  "claim_context": "Office visit on 2026-02-10, modifier 25 applied"
}
```

`carc_code` is required; the others are optional. Group-code prefixes are
accepted in any common form (`CO-4`, `CARC-4`, `4`, `PR-4` all match the same
chunk in the knowledge base).

### Response

```json
{
  "explanation": "The procedure code is inconsistent with the modifier used …",
  "root_cause":  "Wrong modifier appended to CPT line.",
  "next_steps": [
    "Pull the original chart note.",
    "Verify the correct modifier per CPT guidance.",
    "Resubmit with the corrected modifier."
  ],
  "appeal_letter_draft": "[PROVIDER NAME] – [DATE] …",
  "confidence": "high",
  "sources": [
    { "code": "CARC-4", "excerpt": "Code: CARC-4 …" }
  ],
  "llm_metadata": {
    "model":      "claude-sonnet-4-6",
    "cost_cents": 5.21,
    "latency_ms": 980,
    "cache_hit":  false
  }
}
```

`confidence` is derived from retrieval signals, not the LLM:

| Value    | Meaning                                                          |
|----------|------------------------------------------------------------------|
| `high`   | Exact CARC match plus another supporting chunk (RARC, neighbour) |
| `medium` | Exact CARC match only                                            |
| `low`    | No exact CARC match (likely a typo or a code not yet in the KB)  |

A `low` response still returns a body — the LLM is told to flag the gap in
the explanation rather than fabricating payer-specific rules. Appeal letters
always use bracketed placeholders (`[PATIENT NAME]`, `[CLAIM NUMBER]`, etc.)
instead of inventing patient or claim details.

### Errors

| Status | When                                                              |
|--------|-------------------------------------------------------------------|
| 422    | Body fails Pydantic validation (blank `carc_code`, etc.)          |
| 429    | Rate limit exceeded                                               |
| 502    | LLM is unavailable, or returned malformed JSON                    |

### curl example

```bash
curl -X POST http://localhost:8000/api/v1/denials/explain \
  -H 'Content-Type: application/json' \
  -d '{
    "carc_code":     "CO-4",
    "rarc_code":     "N519",
    "payer":         "Aetna",
    "claim_context": "Office visit on 2026-02-10, modifier 25 applied"
  }' | jq
```

The CARC/RARC knowledge base must be populated first (see *Knowledge base &
RAG → Ingesting CARC/RARC codes* above) or the response will degrade to
`confidence: "low"`.

---

## Denial Decoder UI

The frontend page at **`/denials/decode`** is the first user-facing surface.
Two-column on desktop (form left, results right), single-column on mobile.

- **Form** (`components/denials/denial-form.tsx`) — react-hook-form +
  zodResolver. CARC code is a cmdk-backed combobox seeded with the 40 most
  common CARCs from `reference-data.ts`; payer is a similar combobox seeded
  with 20 top US payers. Both accept free-text entries — the lists are hints,
  not enums. Claim context is capped at 500 chars with a live counter.
- **Results** (`components/denials/denial-results.tsx`) — four tabs
  (Explanation, Root cause, Next steps, Appeal letter) with a confidence
  badge pinned to the top-right and a muted metadata strip
  (`llm-metadata-strip.tsx`) in the card footer showing the model, cost in
  cents, latency, and a cache-hit indicator.
- **Appeal letter** (`appeal-letter-panel.tsx`) — toggles between a styled
  preview and an editable Textarea, with Copy and Reset buttons.
- **States** — `results-skeleton.tsx` for loading (no spinners), plus
  dedicated `empty-state.tsx` and `error-state.tsx` components. Errors are
  routed through `DenialApiError` in `lib/api/denials.ts` so 429
  (rate-limited), 502 (LLM down), and 4xx (validation) each get distinct
  user-facing copy. Success and failure also fire sonner toasts.

Frontend-side rate-limit and error handling lives in `lib/api/denials.ts`;
network state is managed by `@tanstack/react-query` via a single QueryClient
mounted in `components/providers.tsx`.

### Running locally

```bash
docker compose up        # backend on :8000, frontend on :3000
open http://localhost:3000/denials/decode
```

The backend's CORS allowlist (`backend/app/core/config.py → cors_origins`)
already includes `http://localhost:3000`; override with
`CORS_ORIGINS=...` in `backend/.env` for any other origin.

### Tests

```bash
cd frontend && pnpm test
```

Vitest covers the zod schema (`components/denials/__tests__/schema.test.ts`)
and the API client error mapping (`lib/api/__tests__/denials.test.ts`).

---

## Authentication (Clerk)

The app is gated by [Clerk](https://clerk.com) on the **free tier** —
no paid features in use. The home page (`/`) stays public; every other
feature route (`/denials/*` and anything added later) requires a signed-in
user.

### One-time setup

1. Create a Clerk application at <https://dashboard.clerk.com>.
   - Development instance is fine for local dev. Production instance is
     created later when shipping to Vercel.
2. From **API keys**, copy the **Publishable key** (`pk_test_...`) and
   the **Secret key** (`sk_test_...`).
3. From your application's home page, copy the **Frontend API URL**
   (looks like `https://clean-walrus-12.clerk.accounts.dev`). This is
   the JWT `iss` — the backend verifies tokens against it.

### Wire it into `.env` files

`frontend/.env.local`:

```bash
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_...
CLERK_SECRET_KEY=sk_test_...
NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in
NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up
NEXT_PUBLIC_CLERK_SIGN_IN_FALLBACK_REDIRECT_URL=/denials/decode
NEXT_PUBLIC_CLERK_SIGN_UP_FALLBACK_REDIRECT_URL=/denials/decode
```

`backend/.env`:

```bash
CLERK_JWT_ISSUER=https://clean-walrus-12.clerk.accounts.dev
# CLERK_JWT_AUDIENCE=  # leave blank — Clerk's default session token has no aud
```

The backend verifies the RS256 signature against
`${CLERK_JWT_ISSUER}/.well-known/jwks.json`, caches the JWKS in-process
for an hour, and rejects any token whose `iss` doesn't match.

### Optional: include the user's email in the JWT

The default Clerk session template doesn't include the email. The
backend falls back to a synthetic placeholder
(`<clerk_user_id>@users.noreply.clerk`) when provisioning, which is fine
for MVP but unhelpful for support and any later "email this user"
features. To wire the real email in:

1. **Dashboard → Sessions → Customize session token**
2. Add `"email": "{{user.primary_email_address}}"` to the JSON.
3. Save. New JWTs include the claim within a minute (token TTL).

### Architecture

- **Frontend**: `<ClerkProvider>` wraps the QueryClient in
  `components/providers.tsx`. `middleware.ts` uses `clerkMiddleware` +
  `createRouteMatcher` to gate `/denials(.*)` (allowlist style — new
  feature routes default to public unless their pattern is added).
  `components/auth-header.tsx` shows sign-in/up CTAs or the
  `<UserButton/>` depending on session state. The denials page calls
  `useAuth().getToken()` and forwards the JWT as a Bearer token.
- **Backend**: `app/auth/clerk.py` wraps `PyJWT`'s `PyJWKClient` — RS256
  verification against the cached JWKS, `iss`/`exp`/`nbf` checks.
  `app/auth/deps.py::get_current_user` is the dependency every protected
  route uses; it parses the bearer header, verifies, then calls
  `UserRepository.get_or_create` (JIT provisioning — see below). The
  resolved `User.id` is also set on `request.state.user_id` so slowapi's
  rate limiter keys per-user, not per-IP.
- **JIT provisioning**: on first sign-in, `users` and `organizations`
  rows are created in one transaction. Solo signups get a personal
  organization on the `free` plan. We chose JIT over a Clerk webhook
  because it's smaller surface area (no public endpoint, no signing
  secret, no retry/idempotency story) — a webhook can be layered on
  later if/when we need `user.deleted` / `user.updated` events.
- **Database**: see migration
  `backend/app/db/migrations/0002_users_organizations.sql`. Apply with:

  ```bash
  docker compose exec postgres \
    psql -U rcm -d rcm -f /app/app/db/migrations/0002_users_organizations.sql
  ```

- **LLM cost attribution**: the surrogate `users.id` is passed to
  `LLMGateway.complete(user_id=...)` and persisted to `llm_calls.user_id`,
  so per-user cost reports come for free.

### What's protected

| Endpoint                       | Auth required | Notes                         |
| ------------------------------ | ------------- | ----------------------------- |
| `GET /health`                  | No            | Liveness probe stays public.  |
| `POST /api/v1/denials/explain` | Yes (Bearer)  | 401 on missing/invalid token. |

### Frontend routes

| Route             | Visibility | Notes                                        |
| ----------------- | ---------- | -------------------------------------------- |
| `/`               | Public     | Health-check landing.                        |
| `/sign-in/*`      | Public     | Clerk-hosted `<SignIn/>`.                    |
| `/sign-up/*`      | Public     | Clerk-hosted `<SignUp/>`.                    |
| `/denials/*`      | Protected  | Middleware redirects to `/sign-in` if anon.  |

### Tests

Auth coverage lives in [`backend/tests/auth/`](backend/tests/auth/):
`FakeVerifier` and `FakeUserRepository` are installed via FastAPI's
dependency overrides, so Clerk is never contacted from CI. Covers 401
for missing / unknown / non-Bearer tokens, 200 for a valid token, JIT
idempotency, and propagation of the surrogate `user_id` into the LLM
gateway.

```bash
make test-backend
```

---

## Next steps

The next milestone is the Prior Auth Letter Builder (component #6).
