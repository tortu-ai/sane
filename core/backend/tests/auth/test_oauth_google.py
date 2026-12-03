# SPDX-License-Identifier: Apache-2.0
"""Tests for Google OAuth (T013, feature 001-auth-providers).

Covers the authorize + callback round trip with the provider mocked at
``sane_core.plugins.builtin.oauth_connect.oauth._fetch_jwks`` and ``sane_core.plugins.builtin.oauth_connect.oauth._exchange_code`` —
the network is never touched. Signed JWTs are minted in-process with a
test RSA key whose public half is returned as the mocked JWKS.

Scenarios per tasks.md T013:
- happy path new user (account created + linked identity row)
- existing-email link path (re-uses the existing user)
- cancelled consent → /login?notice=oauth_cancelled, no session
- tampered state → /login?notice=oauth_invalid, no session
- unverified email → /login?notice=oauth_rejected, no session
- disabled provider → 404
- FR-014: callback-query ``next`` ignored, sealed-cookie ``next`` used
- FR-014: absolute / scheme-relative / ambiguous ``next`` rejected
"""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import ASGITransport, AsyncClient
from joserfc import jwt as joserfc_jwt
from joserfc.jwk import RSAKey
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.models import ExternalIdentity, Session, User
from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.database import get_db, reset_engine
from sane_core.main import create_app
from sane_core.plugins.builtin.oauth_connect import oauth as oauth_mod
from sane_core.plugins.builtin.oauth_connect.oauth import _seal_state, _unseal_state
from sane_core.users import soft_delete_user

# A test RSA key reused across cases — minted once to keep tests fast.
_TEST_KEY = RSAKey.generate_key(2048, parameters={"kid": "test-key-1"})
_TEST_JWKS = {"keys": [_TEST_KEY.as_dict(private=False)]}

GOOGLE_CLIENT_ID = "google-client-id"
GOOGLE_CLIENT_SECRET = "google-client-secret"


# ---------------------------------------------------------------------------
# Test app fixture — Google enabled with credentials, others off
# ---------------------------------------------------------------------------


@pytest.fixture
async def oauth_app(
    monkeypatch: pytest.MonkeyPatch,
    db_engine,
) -> AsyncGenerator[tuple[AsyncClient, async_sessionmaker], None]:
    """Yield ``(client, sessionmaker)`` with Google OAuth wired up."""
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "true")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_ID", GOOGLE_CLIENT_ID)
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_SECRET", GOOGLE_CLIENT_SECRET)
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
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, sessionmaker
    app.dependency_overrides.clear()
    await reset_engine()


# ---------------------------------------------------------------------------
# Helpers — mint signed ID tokens, mock the provider endpoints
# ---------------------------------------------------------------------------


def _mint_id_token(
    *,
    aud: str = GOOGLE_CLIENT_ID,
    iss: str = "https://accounts.google.com",
    sub: str = "google-sub-1",
    email: str = "user@example.com",
    email_verified: bool = True,
    exp_offset: int = 3600,
) -> str:
    """Return an RS256-signed ID token suitable for callback verification."""
    now = int(time.time())
    header: dict[str, Any] = {"alg": "RS256", "kid": _TEST_KEY.kid}
    claims: dict[str, Any] = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "iat": now,
        "exp": now + exp_offset,
    }
    return joserfc_jwt.encode(header, claims, _TEST_KEY)


def _patch_provider(
    monkeypatch: pytest.MonkeyPatch,
    *,
    id_token: str | None = None,
    token_resp: dict[str, Any] | None = None,
    jwks: dict[str, Any] | None = None,
) -> None:
    """Patch the network-touching helpers in ``sane_core.plugins.builtin.oauth_connect.oauth``."""
    chosen_jwks = jwks if jwks is not None else _TEST_JWKS
    chosen_token_resp = (
        token_resp
        if token_resp is not None
        else {
            "access_token": "access-token-value",
            "id_token": id_token if id_token is not None else _mint_id_token(),
            "token_type": "Bearer",
            "expires_in": 3600,
        }
    )

    async def _fake_exchange(**_kwargs: Any) -> dict[str, Any]:
        return chosen_token_resp

    async def _fake_jwks(_url: str) -> dict[str, Any]:
        return chosen_jwks

    monkeypatch.setattr(oauth_mod, "_exchange_code", _fake_exchange)
    monkeypatch.setattr(oauth_mod, "_fetch_jwks", _fake_jwks)


async def _authorize_and_collect(
    client: AsyncClient,
    *,
    next_param: str | None = None,
) -> tuple[str, str]:
    """Hit ``/authorize`` and return ``(state, sealed_cookie)``."""
    url = "/api/v1/auth/oauth/google/authorize"
    if next_param is not None:
        url = f"{url}?next={next_param}"
    resp = await client.get(url, follow_redirects=False)
    assert resp.status_code == 302, resp.text
    sealed = resp.cookies.get("oauth_state")
    assert sealed is not None
    target = urlparse(resp.headers["location"])
    state = parse_qs(target.query)["state"][0]
    return state, sealed


# ---------------------------------------------------------------------------
# /authorize — 302 to Google + sealed cookie set
# ---------------------------------------------------------------------------


async def test_authorize_redirects_to_google_with_pkce_and_state(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """authorize endpoint sets the sealed cookie and 302s to Google."""
    client, _ = oauth_app
    resp = await client.get("/api/v1/auth/oauth/google/authorize", follow_redirects=False)
    assert resp.status_code == 302
    assert "oauth_state" in resp.cookies
    location = urlparse(resp.headers["location"])
    assert location.netloc == "accounts.google.com"
    params = parse_qs(location.query)
    assert params["response_type"] == ["code"]
    assert params["client_id"] == [GOOGLE_CLIENT_ID]
    assert params["code_challenge_method"] == ["S256"]
    assert params["scope"] == ["openid email profile"]
    assert "state" in params
    assert "code_challenge" in params


async def test_authorize_unknown_provider_returns_404(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Unknown provider → 404."""
    client, _ = oauth_app
    resp = await client.get("/api/v1/auth/oauth/yahoo/authorize")
    assert resp.status_code == 404


async def test_authorize_unsafe_next_query_is_dropped(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """``next=https://evil`` on authorize is normalized to ``/`` rather than
    bound into the sealed cookie verbatim."""
    client, _ = oauth_app
    _, sealed = await _authorize_and_collect(client, next_param="https://evil.example/path")
    # Decoding here is via the same Fernet machinery — easier than parsing
    # the cookie ourselves: simulate the callback being called with a
    # benign next so we can see what target the cookie shipped.
    payload = _unseal_state(sealed, get_settings())
    assert payload is not None
    assert payload["next"] == "/"


# ---------------------------------------------------------------------------
# /callback — disabled / unknown provider
# ---------------------------------------------------------------------------


async def test_callback_unknown_provider_returns_404(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    client, _ = oauth_app
    resp = await client.get(
        "/api/v1/auth/oauth/yahoo/callback?code=c&state=s",
        follow_redirects=False,
    )
    assert resp.status_code == 404


async def test_authorize_disabled_provider_returns_404(
    monkeypatch: pytest.MonkeyPatch, db_engine, oauth_app
) -> None:
    """If Google credentials are missing, the provider is effectively
    disabled and authorize returns 404."""
    client, _ = oauth_app
    # Disable Google via env, rebuild Settings, but keep our client wired up.
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "false")
    get_settings.cache_clear()
    resp = await client.get("/api/v1/auth/oauth/google/authorize")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# /callback — happy paths
# ---------------------------------------------------------------------------


async def test_callback_creates_new_user_and_session(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Happy path: new email → new user + linked identity + session cookie."""
    client, sessionmaker = oauth_app
    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, id_token=_mint_id_token(email="new@example.com"))

    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.text
    assert resp.headers["location"] == "/"
    assert SESSION_COOKIE_NAME in resp.cookies

    async with sessionmaker() as session:
        users = (await session.execute(select(User))).scalars().all()
        assert len(users) == 1
        assert users[0].email == "new@example.com"
        idents = (await session.execute(select(ExternalIdentity))).scalars().all()
        assert len(idents) == 1
        assert idents[0].provider == "google"
        assert idents[0].subject == "google-sub-1"


async def test_callback_links_existing_email_account(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Existing email → no new user; identity row appended."""
    client, sessionmaker = oauth_app
    async with sessionmaker() as session:
        await create_user(session, email="existing@example.com", password="password123")
        await session.commit()

    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, id_token=_mint_id_token(email="existing@example.com"))

    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert SESSION_COOKIE_NAME in resp.cookies

    async with sessionmaker() as session:
        users = (await session.execute(select(User))).scalars().all()
        assert len(users) == 1  # no duplicate
        # Never-verified password signup: password dropped on the verified link (H1).
        assert users[0].hashed_password is None
        idents = (await session.execute(select(ExternalIdentity))).scalars().all()
        assert len(idents) == 1


async def test_callback_deleted_account_redirects_with_notice(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """A soft-deleted account lands on the login page with a notice, no session."""
    client, sessionmaker = oauth_app
    async with sessionmaker() as session:
        user = await create_user(session, email="gone@example.com", password="password123")
        await soft_delete_user(session, user)
        await session.commit()

    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, id_token=_mint_id_token(email="gone@example.com"))

    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=account_deleted"
    assert SESSION_COOKIE_NAME not in resp.cookies

    async with sessionmaker() as session:
        assert (await session.execute(select(Session))).scalars().all() == []


async def test_authorize_is_rate_limited(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    client, _ = oauth_app
    monkeypatch.setenv("RATE_LIMIT_OAUTH", "1/minute")
    get_settings.cache_clear()
    url = "/api/v1/auth/oauth/google/authorize"
    assert (await client.get(url, follow_redirects=False)).status_code == 302
    second = await client.get(url, follow_redirects=False)
    assert second.status_code == 429
    assert second.json()["error"] == "rate_limited"


# ---------------------------------------------------------------------------
# /callback — failure paths
# ---------------------------------------------------------------------------


async def test_callback_cancelled_consent_redirects_with_notice(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    client, sessionmaker = oauth_app
    resp = await client.get(
        "/api/v1/auth/oauth/google/callback?error=access_denied",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_cancelled"
    assert SESSION_COOKIE_NAME not in resp.cookies
    async with sessionmaker() as session:
        assert (await session.execute(select(Session))).first() is None


@pytest.mark.asvs("V2.3.1")
async def test_callback_tampered_state_redirects_with_invalid(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """State mismatch → /login?notice=oauth_invalid, no session created."""
    client, sessionmaker = oauth_app
    _state, sealed = await _authorize_and_collect(client)
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        "/api/v1/auth/oauth/google/callback?code=abc&state=NOT_THE_REAL_STATE",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"
    assert SESSION_COOKIE_NAME not in resp.cookies
    async with sessionmaker() as session:
        assert (await session.execute(select(User))).first() is None


async def test_callback_missing_cookie_redirects_with_invalid(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    client, _ = oauth_app
    resp = await client.get(
        "/api/v1/auth/oauth/google/callback?code=c&state=s",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_unverified_email_redirects_with_rejected(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """email_verified: false → /login?notice=oauth_rejected."""
    client, sessionmaker = oauth_app
    state, sealed = await _authorize_and_collect(client)
    _patch_provider(
        monkeypatch,
        id_token=_mint_id_token(email="unverified@example.com", email_verified=False),
    )
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_rejected"
    assert SESSION_COOKIE_NAME not in resp.cookies
    async with sessionmaker() as session:
        assert (await session.execute(select(User))).first() is None


@pytest.mark.asvs("V9.1.1")
async def test_callback_bad_id_token_signature_redirects_with_invalid(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """A token signed by a key not in the JWKS is rejected as invalid."""
    client, _ = oauth_app
    state, sealed = await _authorize_and_collect(client)
    other_key = RSAKey.generate_key(2048, parameters={"kid": "other-key"})
    other_jwks = {"keys": [other_key.as_dict(private=False)]}
    _patch_provider(monkeypatch, jwks=other_jwks)
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


# ---------------------------------------------------------------------------
# FR-014 — sealed-cookie-only ``next`` with re-validation at use time
# ---------------------------------------------------------------------------


async def test_callback_uses_sealed_cookie_next_ignoring_query(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """FR-014: ``next`` on the callback URL is ignored; sealed value wins."""
    client, _ = oauth_app
    state, sealed = await _authorize_and_collect(client, next_param="/workspace")
    _patch_provider(monkeypatch)
    client.cookies.set("oauth_state", sealed)
    # Attacker-supplied next on the callback URL points at /pwned — must be
    # ignored in favor of the sealed-cookie /workspace.
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}&next=/pwned",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/workspace"


async def test_callback_rejects_sealed_cookie_absolute_next(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """FR-014: absolute URLs in the sealed cookie are refused.

    Constructed by sealing a hostile payload directly (the authorize
    endpoint's own validation would have rewritten it to ``/``).
    """
    client, _ = oauth_app

    state = "the-state-value"
    sealed = _seal_state(
        {
            "state": state,
            "code_verifier": "c" * 64,
            "provider": "google",
            "next": "https://evil.example/path",
            "redirect_uri": "http://test/api/v1/auth/oauth/google/callback",
        },
        get_settings(),
    )
    client.cookies.set("oauth_state", sealed)
    _patch_provider(monkeypatch)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"
    assert SESSION_COOKIE_NAME not in resp.cookies


@pytest.mark.asvs("V1.2.2")
async def test_callback_rejects_sealed_cookie_scheme_relative_next(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """FR-014: scheme-relative ``//evil`` rejected."""
    client, _ = oauth_app

    state = "scheme-rel-state"
    sealed = _seal_state(
        {
            "state": state,
            "code_verifier": "c" * 64,
            "provider": "google",
            "next": "//evil.example/path",
            "redirect_uri": "http://test/api/v1/auth/oauth/google/callback",
        },
        get_settings(),
    )
    client.cookies.set("oauth_state", sealed)
    _patch_provider(monkeypatch)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_invalid_token_iss_redirects_with_invalid(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Wrong iss claim → oauth_invalid."""
    client, _ = oauth_app
    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, id_token=_mint_id_token(iss="https://attacker.example"))
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_invalid_token_aud_redirects_with_invalid(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Wrong aud claim → oauth_invalid."""
    client, _ = oauth_app
    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, id_token=_mint_id_token(aud="someone-else"))
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


@pytest.mark.asvs("V9.2.1")
async def test_callback_expired_id_token_redirects_with_invalid(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Expired exp claim → oauth_invalid."""
    client, _ = oauth_app
    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, id_token=_mint_id_token(exp_offset=-3600))
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_missing_id_token_redirects_with_invalid(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Token response without id_token → oauth_invalid."""
    client, _ = oauth_app
    state, sealed = await _authorize_and_collect(client)
    _patch_provider(monkeypatch, token_resp={"access_token": "a", "token_type": "Bearer"})
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_sealed_cookie_missing_verifier_redirects_with_invalid(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """Sealed cookie missing code_verifier (tampered payload) → oauth_invalid."""
    client, _ = oauth_app

    state = "missing-verifier-state"
    sealed = _seal_state(
        {
            "state": state,
            # no code_verifier
            "provider": "google",
            "next": "/",
            "redirect_uri": "http://test/api/v1/auth/oauth/google/callback",
        },
        get_settings(),
    )
    client.cookies.set("oauth_state", sealed)
    _patch_provider(monkeypatch)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_tampered_sealed_cookie_redirects_with_invalid(
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """A garbage sealed cookie value (Fernet InvalidToken) → oauth_invalid."""
    client, _ = oauth_app
    client.cookies.set("oauth_state", "this-is-not-a-valid-fernet-token")
    resp = await client.get(
        "/api/v1/auth/oauth/google/callback?code=c&state=s",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"


async def test_callback_rejects_sealed_cookie_backslash_next(
    monkeypatch: pytest.MonkeyPatch,
    oauth_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """FR-014: paths with ``\\`` rejected as ambiguous-separator."""
    client, _ = oauth_app

    state = "backslash-state"
    sealed = _seal_state(
        {
            "state": state,
            "code_verifier": "c" * 64,
            "provider": "google",
            "next": "/\\evil.example/path",
            "redirect_uri": "http://test/api/v1/auth/oauth/google/callback",
        },
        get_settings(),
    )
    client.cookies.set("oauth_state", sealed)
    _patch_provider(monkeypatch)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == "/login?notice=oauth_invalid"
