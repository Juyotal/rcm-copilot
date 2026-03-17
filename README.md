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
│   │   ├── api/           # FastAPI routers (health today, features next)
│   │   ├── services/      # Business logic (empty)
│   │   ├── llm/           # LLM adapters (empty)
│   │   ├── db/            # Database layer (empty)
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

Next.js 14 App Router. `app/page.tsx` is a client component that calls
`GET /health` through `lib/api.ts`. `NEXT_PUBLIC_API_URL` points the browser at
`http://localhost:8000` by default.

shadcn/ui is initialized (see `components.json`) but no components are
installed yet. Add one with:

```bash
docker compose run --rm frontend pnpm dlx shadcn@latest add button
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

## Next steps

The scaffold intentionally contains no business logic, LLM calls, auth, or
database code. Those land in subsequent commits alongside the three MVP
features.
