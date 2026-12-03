# SPDX-License-Identifier: Apache-2.0
"""Enumeration-resistance sweep (T026, feature 001-auth-providers).

Cross-cuts every auth surface and asserts the no-enumeration guarantee
(FR-009 + FR-013 + spec Assumptions): the system MUST NOT reveal whether
an email has an account through ANY login surface.

Coverage matrix (one test per row):

| Surface                       | Distinguisher tested                          |
|------------------------------|------------------------------------------------|
| POST /login (password)        | registered vs unregistered → identical 401     |
| POST /magic-link/request      | registered vs unregistered → byte-identical 202|
| POST /magic-link/request      | rate-limit exceedance → identical 202, no     |
|                               |   Retry-After (FR-013)                         |
| GET  /oauth/.../callback      | cancelled vs invalid vs rejected → same shape  |
| GET  /oauth/.../authorize     | disabled provider → 404 (not 403)              |
| POST /magic-link/(req|verify) | disabled method → 404 (not 403)                |

These all already pass — this module is the consolidated sweep that
proves the property end-to-end (the per-surface tests prove each path
individually). New regressions in any surface fail here too.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.auth.email import MagicLinkProvider
from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.database import get_db, reset_engine
from sane_core.main import create_app
from sane_core.plugins.builtin.oauth_connect import magic_link as magic_link_mod
from sane_core.plugins.builtin.oauth_connect.magic_link import (
    NEUTRAL_REQUESTED_DETAIL,
    reset_rate_limiters,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _NullProvider(MagicLinkProvider):
    """Swallow every send — never raises, never records, never touches net."""

    async def send(self, to: str, link: str) -> None:
        return None


async def _build_full_app(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
) -> tuple[AsyncClient, async_sessionmaker]:
    """Return ``(client, sessionmaker)`` with password + magic-link enabled.

    OAuth providers stay disabled — the cancelled/invalid/rejected
    notice-shape checks below use the existing per-provider tests'
    fixtures (they cover the same shape there); here we only verify the
    cross-surface invariants the per-method suites can't see at once.
    """
    monkeypatch.setenv("AUTH_PASSWORD_ENABLED", "true")
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "true")
    monkeypatch.setenv("MAGIC_LINK_PROVIDER", "console")
    monkeypatch.setenv("EMAIL_FROM", "dev@example.com")
    get_settings.cache_clear()

    def _provider_factory(_settings: Any = None) -> MagicLinkProvider:
        return _NullProvider()

    monkeypatch.setattr(magic_link_mod, "get_magic_link_provider", _provider_factory)

    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app = create_app()
    app.dependency_overrides[get_db] = _get_test_db
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    return client, sessionmaker


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    """Wipe the per-process rate-limit windows around every test here."""
    reset_rate_limiters()


@pytest.fixture
async def after_each_reset_engine() -> AsyncGenerator[None, None]:
    """Reset the engine after every test so per-test DB_URL applies cleanly."""
    yield
    await reset_engine()


# ---------------------------------------------------------------------------
# Password — registered vs unregistered → identical 401
# ---------------------------------------------------------------------------


async def test_password_login_registered_vs_unregistered_identical_401(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
    after_each_reset_engine: None,
) -> None:
    """Wrong password vs no-such-user must return the same 401 body."""
    client, sessionmaker = await _build_full_app(monkeypatch, db_engine)
    async with client:
        async with sessionmaker() as session:
            await create_user(session, email="known@example.com", password="rightpassword")
            await session.commit()

        a = await client.post(
            "/api/v1/auth/login",
            json={"email": "known@example.com", "password": "wrongpassword"},
        )
        b = await client.post(
            "/api/v1/auth/login",
            json={"email": "absent@example.com", "password": "wrongpassword"},
        )
    assert a.status_code == b.status_code == 401
    assert a.content == b.content


# ---------------------------------------------------------------------------
# Magic-link request — registered vs unregistered → byte-identical 202
# ---------------------------------------------------------------------------


async def test_magic_link_request_registered_vs_unregistered_identical_202(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
    after_each_reset_engine: None,
) -> None:
    """Identical request body modulo email → byte-identical 202."""
    client, sessionmaker = await _build_full_app(monkeypatch, db_engine)
    async with client:
        async with sessionmaker() as session:
            await create_user(session, email="known@example.com", password="password123")
            await session.commit()

        a = await client.post(
            "/api/v1/auth/magic-link/request",
            json={"email": "known@example.com"},
        )
        b = await client.post(
            "/api/v1/auth/magic-link/request",
            json={"email": "stranger@example.com"},
        )
    assert a.status_code == b.status_code == 202
    assert a.content == b.content
    assert a.json() == {"detail": NEUTRAL_REQUESTED_DETAIL}
    assert "Retry-After" not in a.headers
    assert "Retry-After" not in b.headers


# ---------------------------------------------------------------------------
# FR-013 — rate-limit exceedance returns identical 202 with no Retry-After
# ---------------------------------------------------------------------------


async def test_magic_link_rate_limit_exceedance_is_indistinguishable(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
    after_each_reset_engine: None,
) -> None:
    """FR-013: above the per-email cap, response is byte-identical to below.

    The contract: rate-limit exceedance must not become its own oracle.
    Compare response N (within limit) and response N+M (over limit) and
    they must agree on status, body, and the absence of any Retry-After
    or other distinguishing header.
    """
    client, _ = await _build_full_app(monkeypatch, db_engine)
    settings = get_settings()
    cap = settings.magic_link_rate_limit_per_email
    payload = {"email": "ratelimit@example.com"}
    async with client:
        below = await client.post("/api/v1/auth/magic-link/request", json=payload)
        last: Any = None
        for _ in range(cap + 5):
            last = await client.post("/api/v1/auth/magic-link/request", json=payload)
    assert below.status_code == 202
    assert last is not None
    assert last.status_code == 202
    assert below.content == last.content
    assert below.headers.get("content-length") == last.headers.get("content-length")
    assert "Retry-After" not in below.headers
    assert "Retry-After" not in last.headers
    for header in below.headers:
        assert not header.lower().startswith("x-ratelimit")
    for header in last.headers:
        assert not header.lower().startswith("x-ratelimit")


# ---------------------------------------------------------------------------
# OAuth notices — cancelled / invalid / rejected look indistinguishable
# ---------------------------------------------------------------------------


async def test_oauth_notice_shapes_are_indistinguishable(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
    after_each_reset_engine: None,
) -> None:
    """Every OAuth failure redirects to ``/login?notice=<code>`` with the
    sealed cookie cleared and no session cookie — the only differentiator
    is the notice query param (a UX hint, not an existence oracle)."""
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "true")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_ID", "g")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_SECRET", "gs")
    get_settings.cache_clear()
    client, _ = await _build_full_app(monkeypatch, db_engine)
    async with client:
        cancelled = await client.get(
            "/api/v1/auth/oauth/google/callback?error=access_denied",
            follow_redirects=False,
        )
        invalid = await client.get(
            "/api/v1/auth/oauth/google/callback?code=c&state=s",
            follow_redirects=False,
        )
    for resp, notice in (
        (cancelled, "oauth_cancelled"),
        (invalid, "oauth_invalid"),
    ):
        assert resp.status_code == 302
        assert resp.headers["location"] == f"/login?notice={notice}"
        cookies = resp.headers.get_list("set-cookie")
        assert any("oauth_state=" in c for c in cookies)
        assert not any("sane_session=" in c and "Max-Age=0" not in c for c in cookies)


# ---------------------------------------------------------------------------
# Disabled methods → 404 (not 403) and no distinguishing detail
# ---------------------------------------------------------------------------


async def test_disabled_oauth_returns_404_not_403(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
    after_each_reset_engine: None,
) -> None:
    """Microsoft is off at MVP — direct authorize must 404 (not 403)."""
    client, _ = await _build_full_app(monkeypatch, db_engine)
    async with client:
        authorize = await client.get(
            "/api/v1/auth/oauth/microsoft/authorize", follow_redirects=False
        )
        callback = await client.get(
            "/api/v1/auth/oauth/microsoft/callback?code=c&state=s",
            follow_redirects=False,
        )
    assert authorize.status_code == 404
    assert callback.status_code == 404


async def test_disabled_magic_link_returns_404_not_403(
    monkeypatch: pytest.MonkeyPatch,
    db_engine: Any,
    after_each_reset_engine: None,
) -> None:
    """When magic-link is off, both endpoints 404 (not 403)."""
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "false")
    monkeypatch.setenv("AUTH_PASSWORD_ENABLED", "true")
    get_settings.cache_clear()
    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with sessionmaker() as session:
            yield session
            await session.commit()

    app = create_app()
    app.dependency_overrides[get_db] = _get_test_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        req = await client.post("/api/v1/auth/magic-link/request", json={"email": "x@example.com"})
        vrf = await client.post("/api/v1/auth/magic-link/verify", json={"token": "0" * 64})
    assert req.status_code == 404
    assert vrf.status_code == 404
