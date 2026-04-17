"""Clerk JWT verifier.

Clerk-issued session tokens are RS256 JWTs signed with a key from the
instance's JWKS endpoint (`{issuer}/.well-known/jwks.json`). This module
fetches the JWKS once, caches it in-process, and exposes a single
`verify_token` coroutine that returns the decoded claims or raises
`InvalidTokenError`.

We deliberately keep this tiny: no Clerk SDK dependency, no networked
user lookup. The JWT carries everything we need on the hot path —
`sub` (clerk user id) and any custom claims wired into the Clerk
session template. Email is fetched lazily by the JIT-provisioning code
when it needs to create a user row, *not* on every request.

Tests substitute a `FakeVerifier` via FastAPI's dependency override
system; we never hit Clerk's API from the test suite.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
import structlog
from jwt import PyJWKClient
from jwt.exceptions import PyJWTError

from app.core.config import settings

log = structlog.get_logger(__name__)


class InvalidTokenError(Exception):
    """Raised when the bearer token is missing, malformed, expired,
    signed by an unknown key, or otherwise fails verification."""


@dataclass(frozen=True)
class ClerkClaims:
    """The slice of the Clerk JWT we actually consume.

    Email is optional because the default Clerk session token doesn't
    include it; we fall back to the Clerk Backend API in the
    provisioning code if absent.
    """

    clerk_user_id: str
    email: str | None
    raw: dict[str, Any]


class ClerkJWTVerifier:
    """Verifies a Clerk-issued RS256 JWT against the instance's JWKS.

    The JWKS client is created lazily on first use so importing this
    module is cheap and works in test environments that never set the
    issuer.
    """

    def __init__(
        self,
        *,
        issuer: str,
        jwks_url: str | None = None,
        audience: str | None = None,
        cache_seconds: int = 3600,
    ) -> None:
        self._issuer = issuer.rstrip("/")
        self._jwks_url = jwks_url or (
            f"{self._issuer}/.well-known/jwks.json" if self._issuer else ""
        )
        self._audience = audience or None
        self._cache_seconds = cache_seconds
        self._client: PyJWKClient | None = None

    def _client_for(self) -> PyJWKClient:
        if not self._jwks_url:
            raise InvalidTokenError(
                "Clerk issuer is not configured (set CLERK_JWT_ISSUER)."
            )
        if self._client is None:
            self._client = PyJWKClient(
                self._jwks_url,
                cache_keys=True,
                lifespan=self._cache_seconds,
            )
        return self._client

    def verify(self, token: str) -> ClerkClaims:
        if not token:
            raise InvalidTokenError("missing bearer token")

        try:
            signing_key = self._client_for().get_signing_key_from_jwt(token).key
        except (PyJWTError, httpx.HTTPError) as exc:
            log.warning("auth.jwks_lookup_failed", error=str(exc))
            raise InvalidTokenError(f"jwks lookup failed: {exc}") from exc

        decode_kwargs: dict[str, Any] = {
            "algorithms": ["RS256"],
            "issuer": self._issuer or None,
        }
        if self._audience:
            decode_kwargs["audience"] = self._audience
        else:
            # Clerk's default session token has no `aud` — tell PyJWT not to require it.
            decode_kwargs["options"] = {"verify_aud": False}

        try:
            claims = jwt.decode(token, signing_key, **decode_kwargs)
        except PyJWTError as exc:
            raise InvalidTokenError(f"invalid token: {exc}") from exc

        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub:
            raise InvalidTokenError("token is missing `sub` (clerk user id)")

        # Reject tokens issued in the future or already expired. PyJWT
        # checks `exp` for us; we add a defensive `nbf` check because
        # not every Clerk template emits one.
        nbf = claims.get("nbf")
        if isinstance(nbf, int) and nbf > int(time.time()) + 30:
            raise InvalidTokenError("token not yet valid")

        email = claims.get("email")
        return ClerkClaims(
            clerk_user_id=sub,
            email=email if isinstance(email, str) else None,
            raw=claims,
        )


_default_verifier: ClerkJWTVerifier | None = None


def get_default_verifier() -> ClerkJWTVerifier:
    """Module-level singleton used by the FastAPI dependency.

    Built from `settings`; tests override the dependency rather than
    poking this global.
    """
    global _default_verifier
    if _default_verifier is None:
        _default_verifier = ClerkJWTVerifier(
            issuer=settings.clerk_jwt_issuer,
            jwks_url=settings.clerk_jwks_url or None,
            audience=settings.clerk_jwt_audience or None,
            cache_seconds=settings.clerk_jwks_cache_seconds,
        )
    return _default_verifier
