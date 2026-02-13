# LLM Gateway

The single seam through which all LLM I/O in RCM Copilot flows. **No service code should call `anthropic` or `openai` directly** — import `LLMGateway` instead so cost tracking, caching, retry, and observability are uniform.

## Quick start

```python
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
from redis.asyncio import Redis

from app.core.config import settings
from app.db.engine import get_engine
from app.llm import LLMGateway
from app.llm.cache import LLMCache
from app.llm.providers import AnthropicProvider, OpenAIProvider

gateway = LLMGateway(
    primary=AnthropicProvider(api_key=settings.anthropic_api_key),
    embedder=OpenAIProvider(api_key=settings.openai_api_key),
    cache=LLMCache(Redis.from_url(settings.redis_url)),
    engine=get_engine(),
    request_timeout_seconds=settings.llm_request_timeout_seconds,
    default_cache_ttl_seconds=settings.llm_cache_default_ttl_seconds,
)

resp = await gateway.complete(
    "Summarize this denial code: CO-45",
    model="claude-sonnet-4-6",
    user_id="user-123",
)
print(resp.content, resp.cost_cents, resp.cache_hit)
```

## API

### `complete(...)`

```python
async def complete(
    prompt: str | list[Message],
    *,
    cache_key: str | None = None,         # extra namespace (e.g. tenant id)
    ttl_seconds: int | None = None,       # per-call override; default 7 days
    model: str = "claude-sonnet-4-6",
    max_tokens: int = 1000,
    temperature: float = 0.2,
    response_format: Literal["text", "json"] = "text",
    user_id: str | None = None,
) -> LLMResponse
```

`LLMResponse` carries `content`, `model`, `prompt_tokens`, `completion_tokens`, `cost_cents`, `latency_ms`, and `cache_hit`. Cache hits report `cost_cents=0`.

### `embed(...)`

```python
async def embed(
    texts: list[str],
    model: str = "text-embedding-3-small",
) -> list[list[float]]
```

Cached per-text with no TTL since embeddings are deterministic for a `(model, text)` pair. A partial overlap with prior calls only sends the misses to the provider.

## Behavior

| Concern        | Behavior                                                                                         |
| -------------- | ------------------------------------------------------------------------------------------------ |
| Cache key      | `sha256(messages, model, temperature, response_format, cache_key)`; lives in Redis.              |
| Default TTL    | 7 days for completions, forever for embeddings. Override per call with `ttl_seconds`.            |
| Retry          | Timeout → retry once → raise `LLMUnavailableError`. Non-timeout errors raise immediately.        |
| Fallback       | Not wired yet. Slot in at `LLMGateway._call_with_retry` when a secondary provider is configured. |
| Cost           | Computed from `app/llm/cost.py::MODEL_PRICING`. Update prices in that one file.                  |
| Logging        | One `structlog` event per call (`llm.call`, `llm.complete.timeout`, etc.).                       |
| Persistence    | One row per call to `llm_calls` (skipped if `engine=None`, e.g. in tests).                       |

## Adding a new model

1. Add a `ModelPricing` entry to `MODEL_PRICING` in [`cost.py`](cost.py).
2. If it's served by a new provider, add a `BaseLLMProvider` implementation under [`providers/`](providers/) and register it where the gateway is constructed.
3. That's it — callers can pass `model="..."` immediately.

## Schema

Apply the DDL once per environment:

```bash
psql "$DATABASE_URL" -f app/db/schema.sql
```

## Tests

```bash
pytest tests/llm/ --cov           # 80% gate is enforced via pyproject
```

Unit tests stub providers directly; integration tests in [`test_integration.py`](../../tests/llm/test_integration.py) drive the real SDKs against a stubbed httpx transport (`respx`), so neither path needs network or real API keys.
