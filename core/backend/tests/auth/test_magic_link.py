# SPDX-License-Identifier: Apache-2.0
"""Tests for magic-link request + verify (T020, feature 001-auth-providers).

Covers the whole Phase-4 surface:
- happy path (request → email captured → verify → session created)
- reuse refusal (same token twice → second attempt 401)
- expiry refusal (expired token → 401)
- newest-invalidates-prior (issue twice → older link 401)
- registered-vs-unregistered byte-identical 202s (FR-009)
- provider failure neutrality (sender raises → still 202)
- disabled-method 404 on both /request and /verify
- FR-013 rate limits: email and IP windows; exceedance returns identical
  202 with no Retry-After; logged without the email value
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.email import MagicLinkProvider, get_magic_link_provider
from sane_core.auth.email.console import ConsoleMagicLinkProvider
from sane_core.auth.email.resend import RESEND_API_URL, ResendMagicLinkProvider
from sane_core.auth.models import MagicLinkToken, Session, User
from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.database import get_db, reset_engine
from sane_core.main import create_app
from sane_core.plugins.builtin.oauth_connect import magic_link as magic_link_mod
from sane_core.plugins.builtin.oauth_connect.magic_link import (
    NEUTRAL_REQUESTED_DETAIL,
    VERIFY_REFUSED_DETAIL,
    _SlidingWindow,
    issue_token,
    reset_rate_limiters,
)
from sane_core.users.service import soft_delete_user

# ---------------------------------------------------------------------------
# Test capture provider — records every (to, link) for assertion
# ---------------------------------------------------------------------------


class _CapturingProvider(MagicLinkProvider):
    """Test double that records sent links without touching the network."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, to: str, link: str) -> None:
        self.sent.append((to, link))


class _FailingProvider(MagicLinkProvider):
    """Test double that always raises — verifies FR-009 neutrality."""

    async def send(self, to: str, link: str) -> None:
        raise RuntimeError("simulated delivery failure")


# ---------------------------------------------------------------------------
# Test app fixture — magic-link enabled with the capture provider
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    """Wipe the in-process rate-limit windows around every test."""
    reset_rate_limiters()


@pytest.fixture
async def ml_app(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
) -> AsyncGenerator[tuple[AsyncClient, async_sessionmaker, _CapturingProvider], None]:
    """Yield ``(client, sessionmaker, capturing_provider)``.

    The capture provider is installed by patching
    ``get_magic_link_provider`` so the router picks it up on every call —
    we don't depend on the env-selected provider.
    """
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "true")
    monkeypatch.setenv("MAGIC_LINK_PROVIDER", "console")
    monkeypatch.setenv("EMAIL_FROM", "dev@example.com")
    get_settings.cache_clear()

    capturing = _CapturingProvider()

    def _provider_factory(_settings=None) -> MagicLinkProvider:
        return capturing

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
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, sessionmaker, capturing
    app.dependency_overrides.clear()
    await reset_engine()


def _token_from_link(link: str) -> str:
    """Pull the raw token out of the captured /auth/verify URL."""
    assert "token=" in link
    return link.rsplit("token=", 1)[1]


# ---------------------------------------------------------------------------
# Happy path — request → verify → session
# ---------------------------------------------------------------------------


async def test_request_returns_neutral_202_and_captures_link(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    client, _, capturing = ml_app
    resp = await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "happy@example.com"},
    )
    assert resp.status_code == 202
    assert resp.json() == {"detail": NEUTRAL_REQUESTED_DETAIL}
    assert "Retry-After" not in resp.headers
    assert len(capturing.sent) == 1
    to, link = capturing.sent[0]
    assert to == "happy@example.com"
    assert "/auth/verify?token=" in link


async def test_verify_with_valid_token_opens_session(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    client, sessionmaker, capturing = ml_app
    await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "happy@example.com"},
    )
    raw = _token_from_link(capturing.sent[0][1])

    resp = await client.post(
        "/api/v1/auth/magic-link/verify",
        json={"token": raw},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == "happy@example.com"
    assert SESSION_COOKIE_NAME in resp.cookies

    async with sessionmaker() as session:
        users = (await session.execute(select(User))).scalars().all()
        assert len(users) == 1


# ---------------------------------------------------------------------------
# Reuse + expiry + newest-invalidates-prior (FR-006)
# ---------------------------------------------------------------------------


@pytest.mark.asvs("V2.3.1", "V6.4.1")
async def test_verify_second_use_returns_neutral_401(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    client, _, capturing = ml_app
    await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "twice@example.com"},
    )
    raw = _token_from_link(capturing.sent[0][1])

    first = await client.post("/api/v1/auth/magic-link/verify", json={"token": raw})
    assert first.status_code == 200

    second = await client.post("/api/v1/auth/magic-link/verify", json={"token": raw})
    assert second.status_code == 401
    assert second.json() == {"detail": VERIFY_REFUSED_DETAIL}


@pytest.mark.asvs("V6.4.1")
async def test_verify_expired_token_returns_neutral_401(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    """An expired token is refused via the atomic-claim's expires_at gate."""
    client, sessionmaker, _ = ml_app
    # Hand-issue a token with a past expiry — bypass the request endpoint
    # so we can age it precisely.
    async with sessionmaker() as session:
        _row, raw = await issue_token(session, email="expired@example.com")
        # Roll its expiry back into the past.
        row = (await session.execute(select(MagicLinkToken))).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()

    resp = await client.post("/api/v1/auth/magic-link/verify", json={"token": raw})
    assert resp.status_code == 401
    assert resp.json() == {"detail": VERIFY_REFUSED_DETAIL}


async def test_newest_invalidates_prior_links(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    """Issuing a second token marks the first as used (FR-006)."""
    client, _, capturing = ml_app
    await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "newest@example.com"},
    )
    first_raw = _token_from_link(capturing.sent[0][1])

    await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "newest@example.com"},
    )
    assert len(capturing.sent) == 2
    second_raw = _token_from_link(capturing.sent[1][1])
    assert first_raw != second_raw

    # The older link is now invalidated.
    older = await client.post("/api/v1/auth/magic-link/verify", json={"token": first_raw})
    assert older.status_code == 401

    # The newer link still works.
    newer = await client.post("/api/v1/auth/magic-link/verify", json={"token": second_raw})
    assert newer.status_code == 200


async def test_verify_unknown_token_returns_neutral_401(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    client, _, _ = ml_app
    resp = await client.post(
        "/api/v1/auth/magic-link/verify",
        json={"token": "0" * 64},
    )
    assert resp.status_code == 401
    assert resp.json() == {"detail": VERIFY_REFUSED_DETAIL}


# ---------------------------------------------------------------------------
# Enumeration neutrality (FR-009)
# ---------------------------------------------------------------------------


async def test_registered_vs_unregistered_emails_are_byte_identical(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    client, sessionmaker, _ = ml_app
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
    assert "Retry-After" not in a.headers
    assert "Retry-After" not in b.headers


async def test_provider_failure_still_returns_neutral_202(
    monkeypatch: pytest.MonkeyPatch,
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Delivery raises → visitor still sees the neutral 202 (FR-009)."""
    client, _, _ = ml_app
    failing = _FailingProvider()
    monkeypatch.setattr(magic_link_mod, "get_magic_link_provider", lambda _settings=None: failing)
    with caplog.at_level(
        logging.WARNING, logger="sane_core.plugins.builtin.oauth_connect.magic_link"
    ):
        resp = await client.post(
            "/api/v1/auth/magic-link/request",
            json={"email": "fail@example.com"},
        )
    assert resp.status_code == 202
    assert resp.json() == {"detail": NEUTRAL_REQUESTED_DETAIL}
    assert any("auth.magic_link.delivery_failed" in rec.message for rec in caplog.records)


# ---------------------------------------------------------------------------
# Disabled-method 404
# ---------------------------------------------------------------------------


async def test_request_disabled_returns_404(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
) -> None:
    """Magic link off → 404 on the request endpoint."""
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "false")
    get_settings.cache_clear()
    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with sessionmaker() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db] = _get_test_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/auth/magic-link/request",
            json={"email": "disabled@example.com"},
        )
    app.dependency_overrides.clear()
    await reset_engine()
    assert resp.status_code == 404


async def test_verify_disabled_returns_404(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
) -> None:
    """Magic link off → 404 on the verify endpoint."""
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "false")
    get_settings.cache_clear()
    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with sessionmaker() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db] = _get_test_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/auth/magic-link/verify",
            json={"token": "a" * 64},
        )
    app.dependency_overrides.clear()
    await reset_engine()
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Rate limits (FR-013)
# ---------------------------------------------------------------------------


async def test_email_rate_limit_keeps_response_byte_identical(
    monkeypatch: pytest.MonkeyPatch,
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sixth request inside the window is rate-limited; 202 body unchanged."""
    client, _, capturing = ml_app
    monkeypatch.setenv("MAGIC_LINK_RATE_LIMIT_PER_EMAIL", "5")
    monkeypatch.setenv("MAGIC_LINK_RATE_LIMIT_PER_IP", "1000")
    monkeypatch.setenv("MAGIC_LINK_RATE_WINDOW_MINUTES", "60")
    get_settings.cache_clear()

    sent_before = 0
    responses = []
    with caplog.at_level(logging.INFO, logger="sane_core.plugins.builtin.oauth_connect.magic_link"):
        for _ in range(6):
            r = await client.post(
                "/api/v1/auth/magic-link/request",
                json={"email": "ratelimited@example.com"},
            )
            responses.append(r)
            sent_before = len(capturing.sent)

    assert all(r.status_code == 202 for r in responses)
    # Byte-identical bodies — no Retry-After distinguisher.
    bodies = {r.content for r in responses}
    assert len(bodies) == 1
    assert all("Retry-After" not in r.headers for r in responses)
    # The first 5 sent a link; the 6th must NOT have.
    assert sent_before == 5
    # Log line emitted without the email value.
    rate_lines = [rec for rec in caplog.records if "auth.magic_link.rate_limited" in rec.message]
    assert rate_lines, "expected rate-limit log line"
    for rec in rate_lines:
        assert "ratelimited@example.com" not in rec.message
        assert "reason=email_quota" in rec.message


async def test_ip_rate_limit_keeps_response_byte_identical(
    monkeypatch: pytest.MonkeyPatch,
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """21st request from the same IP is rate-limited; body unchanged."""
    client, _, capturing = ml_app
    monkeypatch.setenv("MAGIC_LINK_RATE_LIMIT_PER_EMAIL", "1000")
    monkeypatch.setenv("MAGIC_LINK_RATE_LIMIT_PER_IP", "2")
    monkeypatch.setenv("MAGIC_LINK_RATE_WINDOW_MINUTES", "60")
    get_settings.cache_clear()

    responses = []
    with caplog.at_level(logging.INFO, logger="sane_core.plugins.builtin.oauth_connect.magic_link"):
        for i in range(3):
            r = await client.post(
                "/api/v1/auth/magic-link/request",
                json={"email": f"unique{i}@example.com"},
            )
            responses.append(r)
    assert all(r.status_code == 202 for r in responses)
    bodies = {r.content for r in responses}
    assert len(bodies) == 1
    assert all("Retry-After" not in r.headers for r in responses)
    # Only 2 emails actually sent.
    assert len(capturing.sent) == 2
    rate_lines = [rec for rec in caplog.records if "auth.magic_link.rate_limited" in rec.message]
    assert any("reason=ip_quota" in rec.message for rec in rate_lines)


# ---------------------------------------------------------------------------
# Console provider self-check — refuses prod instantiation
# ---------------------------------------------------------------------------


def test_console_provider_refuses_production() -> None:
    """ConsoleMagicLinkProvider blows up in production env."""

    class _StubProd:
        is_production = True

    with pytest.raises(RuntimeError):
        ConsoleMagicLinkProvider(email_from="x@y.z", settings=_StubProd())  # type: ignore[arg-type]


async def test_console_provider_logs_link(caplog: pytest.LogCaptureFixture) -> None:
    """The console provider logs the link at INFO so dev/tests can read it."""

    class _StubDev:
        is_production = False

    provider = ConsoleMagicLinkProvider(email_from="dev@example.com", settings=_StubDev())  # type: ignore[arg-type]
    with caplog.at_level(logging.INFO, logger="sane_core.auth.email.console"):
        await provider.send("to@example.com", "https://test/auth/verify?token=abc")
    assert any(
        "auth.magic_link.console_send" in rec.message and "to@example.com" in rec.message
        for rec in caplog.records
    )


# ---------------------------------------------------------------------------
# Provider registry — get_magic_link_provider selects by config
# ---------------------------------------------------------------------------


def test_provider_registry_returns_console_for_console_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``MAGIC_LINK_PROVIDER=console`` → ConsoleMagicLinkProvider."""
    monkeypatch.setenv("MAGIC_LINK_PROVIDER", "console")
    monkeypatch.setenv("EMAIL_FROM", "dev@example.com")
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "true")
    get_settings.cache_clear()

    provider = get_magic_link_provider()
    assert isinstance(provider, ConsoleMagicLinkProvider)


def test_provider_registry_returns_resend_for_resend_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``MAGIC_LINK_PROVIDER=resend`` → ResendMagicLinkProvider."""
    monkeypatch.setenv("MAGIC_LINK_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("EMAIL_FROM", "login@example.com")
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "true")
    get_settings.cache_clear()

    provider = get_magic_link_provider()
    assert isinstance(provider, ResendMagicLinkProvider)


# ---------------------------------------------------------------------------
# Resend provider — httpx POST mocked at the transport layer
# ---------------------------------------------------------------------------


async def test_resend_provider_posts_to_resend_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ResendMagicLinkProvider does the canonical POST shape per research.md R4."""
    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = request.read()
        return httpx.Response(200, json={"id": "re_msg_1"})

    transport = httpx.MockTransport(_handler)

    class _PatchedClient(httpx.AsyncClient):
        def __init__(self, *args: object, **kwargs: object) -> None:
            kwargs["transport"] = transport  # type: ignore[assignment]
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("sane_core.auth.email.resend.httpx.AsyncClient", _PatchedClient)
    provider = ResendMagicLinkProvider(api_key="re_test_key", email_from="from@example.com")
    await provider.send("to@example.com", "https://test/auth/verify?token=xyz")

    assert captured["url"] == RESEND_API_URL
    assert captured["auth"] == "Bearer re_test_key"
    assert b"to@example.com" in captured["body"]  # type: ignore[operator]
    assert b"https://test/auth/verify?token=xyz" in captured["body"]  # type: ignore[operator]


async def test_resend_provider_raises_on_non_2xx(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 4xx from Resend bubbles up so the request endpoint can log + swallow."""

    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"name": "validation_error"})

    transport = httpx.MockTransport(_handler)

    class _PatchedClient(httpx.AsyncClient):
        def __init__(self, *args: object, **kwargs: object) -> None:
            kwargs["transport"] = transport  # type: ignore[assignment]
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("sane_core.auth.email.resend.httpx.AsyncClient", _PatchedClient)
    provider = ResendMagicLinkProvider(api_key="bad-key", email_from="from@example.com")
    with pytest.raises(httpx.HTTPError):
        await provider.send("to@example.com", "https://test/auth/verify?token=xyz")


# ---------------------------------------------------------------------------
# Sliding window edge — expired entries are reaped
# ---------------------------------------------------------------------------


def test_sliding_window_reaps_expired_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Entries older than ``window_seconds`` are popped before the new check."""
    now_holder = [1000.0]

    def _fake_monotonic() -> float:
        return now_holder[0]

    monkeypatch.setattr(
        "sane_core.plugins.builtin.oauth_connect.magic_link.time.monotonic", _fake_monotonic
    )
    window = _SlidingWindow()
    # Record 3 events at t=1000.
    for _ in range(3):
        assert window.check_and_record(key="k", limit=10, window_seconds=60.0)
    # Jump past the window.
    now_holder[0] = 2000.0
    # The next call must reap the prior 3 — count starts at 1.
    assert window.check_and_record(key="k", limit=1, window_seconds=60.0)
    # And one more would exceed the limit-of-1.
    assert not window.check_and_record(key="k", limit=1, window_seconds=60.0)


# ---------------------------------------------------------------------------
# Sign-in event logging (FR-011)
# ---------------------------------------------------------------------------


async def test_verify_success_logs_ok_event(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _sessionmaker, capturing = ml_app
    await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "logme@example.com"},
    )
    raw = _token_from_link(capturing.sent[0][1])
    with caplog.at_level(logging.INFO, logger="sane_core.plugins.builtin.oauth_connect.magic_link"):
        await client.post("/api/v1/auth/magic-link/verify", json={"token": raw})
    assert any("auth.login method=magic_link outcome=ok" in rec.message for rec in caplog.records)
    assert all(raw not in rec.message for rec in caplog.records)


async def test_verify_refusal_logs_refused_event(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _, _ = ml_app
    with caplog.at_level(logging.INFO, logger="sane_core.plugins.builtin.oauth_connect.magic_link"):
        resp = await client.post("/api/v1/auth/magic-link/verify", json={"token": "9" * 64})
    assert resp.status_code == 401
    assert any(
        "auth.login method=magic_link outcome=refused user_id=null" in rec.message
        for rec in caplog.records
    )


# Silence the unused-import warning for Session imported above (kept in
# case future tests want to assert session row counts directly).
_ = Session


async def test_link_ignores_the_host_header(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
) -> None:
    """A spoofed Host header can't redirect the emailed link to another site."""
    client, _, capturing = ml_app
    resp = await client.post(
        "/api/v1/auth/magic-link/request",
        json={"email": "victim@example.com"},
        headers={"Host": "evil.example"},
    )
    assert resp.status_code == 202
    _to, link = capturing.sent[-1]
    assert "evil.example" not in link
    origin = get_settings().cors_origins[0].rstrip("/")
    assert link.startswith(f"{origin}/auth/verify?token=")


def test_build_link_refuses_without_a_configured_origin() -> None:
    """Magic links are built from ALLOWED_ORIGINS, never the request's Host
    header, so with no origin configured there is no safe base to use."""
    from types import SimpleNamespace  # noqa: PLC0415

    from sane_core.plugins.builtin.oauth_connect.magic_link import _build_link  # noqa: PLC0415

    with pytest.raises(RuntimeError, match="ALLOWED_ORIGINS"):
        _build_link(SimpleNamespace(cors_origins=[]), "tok")  # type: ignore[arg-type]
    link = _build_link(SimpleNamespace(cors_origins=["https://app.example/"]), "tok")  # type: ignore[arg-type]
    assert link == "https://app.example/auth/verify?token=tok"


async def test_verify_for_a_deleted_account_answers_account_deleted(
    ml_app: tuple[AsyncClient, async_sessionmaker, _CapturingProvider],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A deleted account's link opens no session; the verify page turns the
    ``account_deleted`` answer into ``/login?notice=account_deleted``."""
    client, sessionmaker, capturing = ml_app
    async with sessionmaker() as session:
        user = await create_user(session, email="gone@example.com", password=None)
        await soft_delete_user(session, user)
        await session.commit()
    await client.post("/api/v1/auth/magic-link/request", json={"email": "gone@example.com"})
    raw = _token_from_link(capturing.sent[0][1])

    with caplog.at_level(logging.INFO, logger="sane_core.plugins.builtin.oauth_connect.magic_link"):
        resp = await client.post("/api/v1/auth/magic-link/verify", json={"token": raw})
    assert resp.status_code == 403
    assert resp.json()["error"] == "account_deleted"
    assert SESSION_COOKIE_NAME not in resp.cookies
    assert any(
        "auth.login method=magic_link outcome=refused user_id=null" in rec.message
        for rec in caplog.records
    )
