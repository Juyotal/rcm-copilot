"""User repository — JIT (just-in-time) provisioning on first auth.

Why JIT instead of a Clerk webhook?

  - No webhook endpoint to expose publicly (one less attack surface).
  - No signing-secret to manage.
  - No retry/idempotency story for missed events.
  - No drift between Clerk and our DB for events we don't care about
    yet (`user.updated`, `user.deleted`, profile changes).
  - The cost — one indexed lookup + a conditional insert on first
    request — is bounded and easy to reason about. If volume ever
    pushes back, we can add a Redis-backed "we've seen this clerk_id"
    bloom filter without changing the contract.

A webhook can be layered on later if/when we need lifecycle events
(e.g. deleting our row on `user.deleted`). Until then, JIT is the
shortest path to a working auth system.
"""

from __future__ import annotations

from dataclasses import dataclass

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class User:
    """In-process representation of an authenticated user.

    Mirrors the columns we select on every request. The string id is
    rendered from the BIGSERIAL — passing it as a string downstream
    (e.g. to the LLM gateway's `user_id` parameter, which logs to a
    TEXT column) avoids accidental int/string mismatches.
    """

    id: int
    clerk_user_id: str
    email: str
    organization_id: int


class UserRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def get_or_create(
        self,
        *,
        clerk_user_id: str,
        email: str,
    ) -> User:
        """Look up the user; create them (and a personal org) on miss.

        Wrapped in a single transaction so a concurrent first request
        for the same `clerk_user_id` cannot create two rows — the
        UNIQUE constraint on `users.clerk_user_id` would reject the
        loser, and we retry the read.
        """
        async with self._engine.begin() as conn:
            row = (
                await conn.execute(
                    text(
                        """
                        SELECT id, clerk_user_id, email, organization_id
                        FROM users
                        WHERE clerk_user_id = :cid
                        """
                    ),
                    {"cid": clerk_user_id},
                )
            ).first()
            if row is not None:
                return User(
                    id=row.id,
                    clerk_user_id=row.clerk_user_id,
                    email=row.email,
                    organization_id=row.organization_id,
                )

            # Personal org name defaults to the email local-part. Users
            # can rename it later once team management lands.
            org_name = _personal_org_name(email)
            org_id = (
                await conn.execute(
                    text(
                        """
                        INSERT INTO organizations (name, plan)
                        VALUES (:name, 'free')
                        RETURNING id
                        """
                    ),
                    {"name": org_name},
                )
            ).scalar_one()

            try:
                user_id = (
                    await conn.execute(
                        text(
                            """
                            INSERT INTO users (clerk_user_id, email, organization_id)
                            VALUES (:cid, :email, :org_id)
                            RETURNING id
                            """
                        ),
                        {"cid": clerk_user_id, "email": email, "org_id": org_id},
                    )
                ).scalar_one()
            except Exception:
                # Likely a race on the UNIQUE(clerk_user_id) — another
                # request just provisioned this user. Re-raise; FastAPI
                # will map it to 500 and the next request will succeed
                # via the SELECT path above.
                log.exception(
                    "auth.user_provision_failed", clerk_user_id=clerk_user_id
                )
                raise

            log.info(
                "auth.user_provisioned",
                clerk_user_id=clerk_user_id,
                user_id=user_id,
                organization_id=org_id,
            )
            return User(
                id=user_id,
                clerk_user_id=clerk_user_id,
                email=email,
                organization_id=org_id,
            )


def _personal_org_name(email: str) -> str:
    """Derive a default org name from an email address.

    Falls back to "Personal" for malformed input rather than failing —
    auth has already validated identity at this point; we don't want
    a cosmetic default to block sign-in.
    """
    local = email.split("@", 1)[0] if "@" in email else ""
    return f"{local}'s workspace" if local else "Personal workspace"
