"""Reusable fakes for auth tests.

`FakeVerifier` and `FakeUserRepository` are installed via FastAPI's
dependency override system so no test ever touches Clerk or Postgres.
The fakes are deliberately dumb: token strings map directly to claims,
and "DB" lookups happen out of a dict.
"""

from __future__ import annotations

from app.auth.clerk import ClerkClaims, InvalidTokenError
from app.auth.users import User


class FakeVerifier:
    """Maps a token string -> claims (or raises).

    Usage:
        v = FakeVerifier()
        v.register("good-token", clerk_user_id="user_abc", email="a@b.com")
        v.verify("good-token")  # returns ClerkClaims
        v.verify("bad-token")   # raises InvalidTokenError
    """

    def __init__(self) -> None:
        self._tokens: dict[str, ClerkClaims] = {}

    def register(
        self,
        token: str,
        *,
        clerk_user_id: str,
        email: str | None = None,
    ) -> None:
        self._tokens[token] = ClerkClaims(
            clerk_user_id=clerk_user_id,
            email=email,
            raw={"sub": clerk_user_id, "email": email},
        )

    def verify(self, token: str) -> ClerkClaims:
        if token not in self._tokens:
            raise InvalidTokenError("unknown token (fake verifier)")
        return self._tokens[token]


class FakeUserRepository:
    """In-memory user store with the same get_or_create contract.

    Provisions a synthetic personal organization id alongside each
    new user so callers can assert that the JIT path ran.
    """

    def __init__(self) -> None:
        self._users: dict[str, User] = {}
        self._next_user_id = 1
        self._next_org_id = 1

    async def get_or_create(self, *, clerk_user_id: str, email: str) -> User:
        existing = self._users.get(clerk_user_id)
        if existing is not None:
            return existing
        user = User(
            id=self._next_user_id,
            clerk_user_id=clerk_user_id,
            email=email,
            organization_id=self._next_org_id,
        )
        self._users[clerk_user_id] = user
        self._next_user_id += 1
        self._next_org_id += 1
        return user

    # Test inspection helpers
    def all_users(self) -> list[User]:
        return list(self._users.values())
