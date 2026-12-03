# SPDX-License-Identifier: Apache-2.0
"""Tests for GET /api/v1/auth/providers (feature 001-auth-providers T007).

The endpoint reflects effectively-enabled methods only:
- A method's enable flag must be True AND any required credentials must be
  set (Google + Microsoft need client_id+client_secret; magic-link with
  the Resend provider needs RESEND_API_KEY + EMAIL_FROM; the console
  provider only needs EMAIL_FROM).
- Disabled OAuth providers are absent from ``oauth`` (not present with
  false) per contracts/auth-api.md.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.config import get_settings
from sane_core.database import get_db, reset_engine
from sane_core.main import create_app


async def _client_with(monkeypatch: pytest.MonkeyPatch, db_engine, **env: str) -> AsyncClient:
    """Build a fresh test client whose Settings reflect ``env`` overrides.

    The default conftest sets only the password method on. Each test here
    flips individual flags and asserts the /providers response narrows or
    widens to match.
    """
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()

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
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def after_each_reset_engine() -> AsyncGenerator[None, None]:
    """Reset the engine after every test so the per-test DB_URL applies cleanly."""
    yield
    await reset_engine()


async def _get(client: AsyncClient) -> dict[str, Any]:
    resp = await client.get("/api/v1/auth/providers")
    assert resp.status_code == 200
    return resp.json()


# ---------------------------------------------------------------------------
# Default conftest state — only password is on
# ---------------------------------------------------------------------------


async def test_providers_baseline_password_only(client: AsyncClient) -> None:
    """conftest defaults: only password is effectively enabled."""
    resp = await client.get("/api/v1/auth/providers")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"password": True, "magic_link": False, "oauth": [], "demo": None}


# ---------------------------------------------------------------------------
# Password flag controls password field
# ---------------------------------------------------------------------------


async def test_providers_password_disabled(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
) -> None:
    """AUTH_PASSWORD_ENABLED=false → password: false in the response.

    Note: with password off, at-least-one-effectively-enabled requires
    something else on — we enable magic-link with the console provider
    so Settings() validates.
    """
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_PASSWORD_ENABLED="false",
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="console",
        EMAIL_FROM="dev@example.com",
    ) as client:
        body = await _get(client)
    assert body["password"] is False
    assert body["magic_link"] is True


# ---------------------------------------------------------------------------
# Google requires flag AND both credentials
# ---------------------------------------------------------------------------


async def test_providers_google_flag_without_credentials_is_absent(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
    recwarn: pytest.WarningsRecorder,
) -> None:
    """AUTH_GOOGLE_ENABLED=true without credentials → google absent from oauth."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_GOOGLE_ENABLED="true",
        AUTH_GOOGLE_CLIENT_ID="",
        AUTH_GOOGLE_CLIENT_SECRET="",
    ) as client:
        body = await _get(client)
    assert "google" not in body["oauth"]


async def test_providers_google_with_credentials_present(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
) -> None:
    """Both credentials configured → 'google' appears in oauth list."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_GOOGLE_ENABLED="true",
        AUTH_GOOGLE_CLIENT_ID="google-client-id",
        AUTH_GOOGLE_CLIENT_SECRET="google-client-secret",
    ) as client:
        body = await _get(client)
    assert "google" in body["oauth"]


# ---------------------------------------------------------------------------
# Microsoft (MVP default off) — appears only when explicitly enabled + creds
# ---------------------------------------------------------------------------


async def test_providers_microsoft_off_by_default(client: AsyncClient) -> None:
    """MVP default: Microsoft is off → absent from oauth."""
    body = await _get(client)
    assert "microsoft" not in body["oauth"]


async def test_providers_microsoft_enabled_with_credentials(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
) -> None:
    """Microsoft on + both credentials → appears in oauth."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_MICROSOFT_ENABLED="true",
        AUTH_MICROSOFT_CLIENT_ID="ms-client-id",
        AUTH_MICROSOFT_CLIENT_SECRET="ms-client-secret",
    ) as client:
        body = await _get(client)
    assert "microsoft" in body["oauth"]


# ---------------------------------------------------------------------------
# Magic-link: Resend requires API key + from; console requires from
# ---------------------------------------------------------------------------


async def test_providers_magic_link_resend_without_key_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
    recwarn: pytest.WarningsRecorder,
) -> None:
    """Resend provider needs RESEND_API_KEY + EMAIL_FROM."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="resend",
        RESEND_API_KEY="",
        EMAIL_FROM="",
    ) as client:
        body = await _get(client)
    assert body["magic_link"] is False


async def test_providers_magic_link_resend_fully_configured(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
) -> None:
    """Resend provider with both creds → magic_link: true."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="resend",
        RESEND_API_KEY="re_test_key",
        EMAIL_FROM="login@example.com",
    ) as client:
        body = await _get(client)
    assert body["magic_link"] is True


async def test_providers_magic_link_console_requires_email_from(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
) -> None:
    """Console provider only needs EMAIL_FROM (for the log "From" line)."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="console",
        EMAIL_FROM="dev@example.com",
    ) as client:
        body = await _get(client)
    assert body["magic_link"] is True


# ---------------------------------------------------------------------------
# Full matrix — all four on at once
# ---------------------------------------------------------------------------


async def test_providers_all_methods_enabled(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
    after_each_reset_engine: None,
) -> None:
    """All four methods + credentials → password+magic_link+google+microsoft."""
    async with await _client_with(
        monkeypatch,
        db_engine,
        AUTH_PASSWORD_ENABLED="true",
        AUTH_GOOGLE_ENABLED="true",
        AUTH_GOOGLE_CLIENT_ID="g",
        AUTH_GOOGLE_CLIENT_SECRET="gs",
        AUTH_MICROSOFT_ENABLED="true",
        AUTH_MICROSOFT_CLIENT_ID="m",
        AUTH_MICROSOFT_CLIENT_SECRET="ms",
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="console",
        EMAIL_FROM="dev@example.com",
    ) as client:
        body = await _get(client)
    assert body == {
        "password": True,
        "magic_link": True,
        "oauth": ["google", "microsoft"],
        "demo": None,
    }
