"""FastAPI dependencies for authentication.

`get_current_user` is the single seam every protected endpoint goes
through:

    Authorization: Bearer <clerk-jwt>
        -> ClerkJWTVerifier.verify    (signature + iss + exp)
        -> UserRepository.get_or_create (JIT provisioning)
        -> User attached to the request handler

Tests override `get_verifier` (to swap in a FakeVerifier) and
`get_user_repository` (to swap in an in-memory fake) — the dependency
graph never has to call Clerk or hit Postgres in CI.
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.clerk import (
    ClerkClaims,
    ClerkJWTVerifier,
    InvalidTokenError,
    get_default_verifier,
)
from app.auth.users import User, UserRepository
from app.db.engine import get_engine

# `auto_error=False` so we control the 401 response shape (consistent
# JSON `{"detail": "..."}` matching the rest of the API) rather than
# letting FastAPI emit its default 403 for a missing Authorization
# header. The protected-endpoint contract is 401, not 403.
bearer_scheme = HTTPBearer(auto_error=False)


def get_verifier() -> ClerkJWTVerifier:
    return get_default_verifier()


@lru_cache(maxsize=1)
def get_user_repository() -> UserRepository:
    return UserRepository(get_engine())


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    verifier: ClerkJWTVerifier = Depends(get_verifier),
    repo: UserRepository = Depends(get_user_repository),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims: ClerkClaims = verifier.verify(credentials.credentials)
    except InvalidTokenError as exc:
        # Generic message on purpose — never echo the underlying JWT
        # error to clients (could leak whether a signature, expiry, or
        # issuer check failed).
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # Email is needed to provision a row. Clerk's default session
    # token does not include it; configure a custom session template
    # (Dashboard → Sessions → Customize token) to add it, or the
    # provisioning code path falls back to a synthetic placeholder.
    email = claims.email or f"{claims.clerk_user_id}@users.noreply.clerk"

    user = await repo.get_or_create(
        clerk_user_id=claims.clerk_user_id,
        email=email,
    )

    # Expose on request.state so slowapi's key_func (which runs after
    # dep resolution but before the handler body) can key the limiter
    # per-user instead of per-IP.
    request.state.user_id = str(user.id)
    return user
