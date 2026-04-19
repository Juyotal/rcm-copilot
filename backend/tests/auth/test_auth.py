"""Tests for the Clerk-backed auth layer.

Covers:
  - /health stays public (no auth required)
  - Protected endpoints return 401 without a bearer token
  - Protected endpoints return 401 with an invalid bearer token
  - Protected endpoints accept a valid bearer token
  - JIT provisioning creates a User + personal Organization on first
    sign-in, and is idempotent on subsequent requests
  - request.state.user_id is populated so the rate limiter keys per-user

Clerk itself is never reached: we override `get_verifier` and
`get_user_repository` with in-memory fakes, and stub the LLM gateway
exactly as the existing denial-API tests do.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_denial_service
from app.auth.deps import get_user_repository, get_verifier
from app.main import app
from tests.auth.fakes import FakeUserRepository, FakeVerifier


# ---------------------------------------------------------------------
# Minimal denial-service stub — we're not exercising the LLM path here,
# only the auth gate. The service is overridden with an object whose
# .explain() returns a canned response without touching retrieval.
# ---------------------------------------------------------------------


class _StubDenialService:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def explain(self, payload, *, user_id: str | None = None):  # type: ignore[no-untyped-def]
        self.calls.append({"payload": payload.model_dump(), "user_id": user_id})
        from app.services.denial_schemas import (
            DenialExplainResponse,
            LLMMetadata,
        )

        return DenialExplainResponse(
            explanation="stub",
            root_cause="stub",
            next_steps=["a"],
            appeal_letter_draft="stub",
            confidence="high",
            sources=[],
            llm_metadata=LLMMetadata(
                model="stub", cost_cents=0.0, latency_ms=1, cache_hit=False
            ),
        )


@pytest.fixture
def fake_verifier() -> FakeVerifier:
    v = FakeVerifier()
    v.register("good-token", clerk_user_id="user_abc123", email="alice@example.com")
    return v


@pytest.fixture
def fake_repo() -> FakeUserRepository:
    return FakeUserRepository()


@pytest.fixture
def stub_service() -> _StubDenialService:
    return _StubDenialService()


@pytest.fixture
def install_overrides(
    fake_verifier: FakeVerifier,
    fake_repo: FakeUserRepository,
    stub_service: _StubDenialService,
):
    app.dependency_overrides[get_verifier] = lambda: fake_verifier
    app.dependency_overrides[get_user_repository] = lambda: fake_repo
    app.dependency_overrides[get_denial_service] = lambda: stub_service
    yield
    app.dependency_overrides.clear()


async def _post(headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post(
            "/api/v1/denials/explain",
            json={"carc_code": "CO-4"},
            headers=headers,
        )
    return r.status_code, r.json()


# ---------------------------------------------------------------------
# /health stays public
# ---------------------------------------------------------------------


async def test_health_endpoint_is_public(install_overrides) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/health")  # no Authorization header
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# ---------------------------------------------------------------------
# 401 paths
# ---------------------------------------------------------------------


async def test_protected_endpoint_rejects_missing_token(install_overrides) -> None:
    status, body = await _post()
    assert status == 401
    assert "bearer" in body["detail"].lower()


async def test_protected_endpoint_rejects_invalid_token(install_overrides) -> None:
    status, body = await _post(headers={"Authorization": "Bearer this-is-not-valid"})
    assert status == 401
    assert "invalid" in body["detail"].lower() or "expired" in body["detail"].lower()


async def test_protected_endpoint_rejects_non_bearer_scheme(
    install_overrides,
) -> None:
    # Basic auth headers should also be rejected — the scheme must be Bearer.
    status, _ = await _post(headers={"Authorization": "Basic Zm9vOmJhcg=="})
    assert status == 401


# ---------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------


async def test_protected_endpoint_accepts_valid_token(
    install_overrides,
    stub_service: _StubDenialService,
) -> None:
    status, body = await _post(headers={"Authorization": "Bearer good-token"})
    assert status == 200
    assert body["explanation"] == "stub"
    # The service was invoked with the surrogate user id as a string.
    assert stub_service.calls == [
        {"payload": {"carc_code": "CO-4", "rarc_code": None, "payer": None, "claim_context": None}, "user_id": "1"}
    ]


async def test_jit_provisions_user_and_personal_organization(
    install_overrides,
    fake_repo: FakeUserRepository,
) -> None:
    assert fake_repo.all_users() == []
    status, _ = await _post(headers={"Authorization": "Bearer good-token"})
    assert status == 200

    users = fake_repo.all_users()
    assert len(users) == 1
    assert users[0].clerk_user_id == "user_abc123"
    assert users[0].email == "alice@example.com"
    # Personal org was created — id is the auto-incremented value.
    assert users[0].organization_id == 1


async def test_jit_is_idempotent(
    install_overrides,
    fake_repo: FakeUserRepository,
) -> None:
    await _post(headers={"Authorization": "Bearer good-token"})
    await _post(headers={"Authorization": "Bearer good-token"})
    await _post(headers={"Authorization": "Bearer good-token"})

    # Three requests, one user.
    assert len(fake_repo.all_users()) == 1


async def test_user_id_propagates_to_llm_gateway(
    install_overrides,
    stub_service: _StubDenialService,
) -> None:
    """The service's explain() is invoked with user_id=<surrogate id> so
    the LLMGateway records cost against the right user."""
    await _post(headers={"Authorization": "Bearer good-token"})
    assert stub_service.calls[0]["user_id"] == "1"


# ---------------------------------------------------------------------
# Verifier-level checks — exercise the FakeVerifier directly so the
# negative-path semantics stay covered even if the dep wiring changes.
# ---------------------------------------------------------------------


def test_fake_verifier_rejects_unknown_token(fake_verifier: FakeVerifier) -> None:
    from app.auth.clerk import InvalidTokenError

    with pytest.raises(InvalidTokenError):
        fake_verifier.verify("nope")


def test_fake_verifier_returns_claims(fake_verifier: FakeVerifier) -> None:
    claims = fake_verifier.verify("good-token")
    assert claims.clerk_user_id == "user_abc123"
    assert claims.email == "alice@example.com"
    assert claims.raw["sub"] == "user_abc123"
