"""Shared slowapi `Limiter` for the API.

Prefers the authenticated user id (set on `request.state.user_id` by
protected endpoints) so a malicious user can't burn a whole NAT's quota,
and a legitimate office sharing an IP isn't unfairly throttled. Falls
back to the client IP for unauthenticated routes (e.g. /health).

Rate-limit storage defaults to in-memory, which is fine for the
single-process MVP. Multi-instance deployments will need a Redis URI
passed via `storage_uri` — slowapi supports it natively.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

# Conservative default: 30 req/min per user for the denials endpoint.
# The denial decoder is LLM-backed and not cheap; the limit guards
# against accidental loops in the frontend and casual scraping.
DENIALS_EXPLAIN_LIMIT = "30/minute"


def _user_or_ip(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return f"user:{user_id}"
    return get_remote_address(request)


limiter = Limiter(key_func=_user_or_ip)
