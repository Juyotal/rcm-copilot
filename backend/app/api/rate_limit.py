"""Shared slowapi `Limiter` for the API.

Keyed on client IP for the MVP because auth is component #5 and hasn't
landed yet. Once Clerk is wired, swap `get_remote_address` for a custom
key function that prefers `request.state.user_id` and falls back to IP
for unauthenticated routes.

Rate-limit storage defaults to in-memory, which is fine for the
single-process MVP. Multi-instance deployments will need a Redis URI
passed via `storage_uri` — slowapi supports it natively.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

# Conservative default: 30 req/min per IP for the denials endpoint.
# The denial decoder is LLM-backed and not cheap; the limit guards
# against accidental loops in the frontend and casual scraping.
DENIALS_EXPLAIN_LIMIT = "30/minute"

limiter = Limiter(key_func=get_remote_address)
