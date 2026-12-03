# SPDX-License-Identifier: Apache-2.0
"""No sign-in method skips the second step, and a pending session signs nobody in.

Each method (password, magic link, Google; Microsoft shares Google's
callback and ``_sign_in``) is run for a user with two-step on: each leaves a
pending session that ``/me`` and every other protected surface refuses,
until ``/two-step/verify`` takes a code.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.models import Session, TotpAuthenticator, User
from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.connections import crypto
from sane_core.database import get_db, reset_engine
from sane_core.main import create_app
from sane_core.plugins.builtin.oauth_connect.magic_link import issue_token, reset_rate_limiters
from tests.auth.conftest import Clock, totp_code
from tests.auth.test_oauth_google import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    _authorize_and_collect,
    _mint_id_token,
    _patch_provider,
)

pytestmark = pytest.mark.usefixtures("two_step_key")

EMAIL = "admin@example.com"
PASSWORD = "correct-horse-battery-staple"
SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
TS = "/api/v1/auth/two-step"

# Every route a pending session must not reach (all need a signed-in user).
PROTECTED = [
    ("GET", "/api/v1/auth/me"),
    ("GET", "/api/v1/auth/two-step"),
    ("POST", "/api/v1/auth/two-step/enroll"),
    ("GET", "/api/v1/groups"),
    ("GET", "/api/v1/connections"),
    ("GET", "/api/v1/dev/config"),
    ("GET", "/api/v1/auth/connect/providers"),
]


@pytest.fixture
async def sign_in_app(
    monkeypatch: pytest.MonkeyPatch, db_engine
) -> AsyncGenerator[tuple[AsyncClient, async_sessionmaker], None]:
    """Every sign-in method on: password, magic link (captured), Google."""
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "true")
    monkeypatch.setenv("MAGIC_LINK_PROVIDER", "console")
    monkeypatch.setenv("EMAIL_FROM", "dev@example.com")
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "true")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_ID", GOOGLE_CLIENT_ID)
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_SECRET", GOOGLE_CLIENT_SECRET)
    get_settings.cache_clear()
    crypto.reset_cache()
    reset_rate_limiters()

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
    async with sessionmaker() as db:
        user = await create_user(db, email=EMAIL, password=PASSWORD, email_verified=True)
        db.add(
            TotpAuthenticator(
                user_id=user.id,
                encrypted_secret=crypto.encrypt(SECRET),
                key_version=crypto.current_key_version(),
                confirmed_at=datetime.now(UTC),
            )
        )
        await db.commit()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, sessionmaker
    app.dependency_overrides.clear()
    await reset_engine()


async def _assert_pending_then_complete(
    client: AsyncClient, sessionmaker: async_sessionmaker, clock: Clock
) -> None:
    """The cookie holds a pending session: refused everywhere until the code."""
    token = client.cookies.get(SESSION_COOKIE_NAME)
    assert token
    async with sessionmaker() as db:
        rows = (await db.execute(select(Session))).scalars().all()
        assert [r.two_step_pending for r in rows] == [True]

    for method, path in PROTECTED:
        resp = await client.request(method, path)
        assert resp.status_code in (401, 404), (path, resp.status_code)
        assert resp.status_code != 200

    resp = await client.post(f"{TS}/verify", json={"code": totp_code(SECRET, clock.step)})
    assert resp.status_code == 200, resp.text
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL


async def test_password_login_needs_the_second_step(
    sign_in_app: tuple[AsyncClient, async_sessionmaker], clock: Clock
) -> None:
    client, sessionmaker = sign_in_app
    resp = await client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert resp.status_code == 200
    assert resp.json() == {"two_step_required": True}  # nothing about the user yet
    await _assert_pending_then_complete(client, sessionmaker, clock)


async def test_magic_link_needs_the_second_step(
    sign_in_app: tuple[AsyncClient, async_sessionmaker], clock: Clock
) -> None:
    client, sessionmaker = sign_in_app
    async with sessionmaker() as db:
        _row, raw = await issue_token(db, email=EMAIL, settings=get_settings())
        await db.commit()
    resp = await client.post("/api/v1/auth/magic-link/verify", json={"token": raw})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"two_step_required": True}
    await _assert_pending_then_complete(client, sessionmaker, clock)


async def test_google_sign_in_needs_the_second_step(
    monkeypatch: pytest.MonkeyPatch,
    sign_in_app: tuple[AsyncClient, async_sessionmaker],
    clock: Clock,
) -> None:
    client, sessionmaker = sign_in_app
    state, sealed = await _authorize_and_collect(client, next_param="/settings")
    _patch_provider(monkeypatch, id_token=_mint_id_token(email=EMAIL))
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text
    location = urlparse(resp.headers["location"])
    assert location.path == "/login/two-step"
    assert parse_qs(location.query) == {"next": ["/settings"]}
    client.cookies.delete("oauth_state")
    await _assert_pending_then_complete(client, sessionmaker, clock)


async def test_google_sign_in_without_two_step_goes_straight_to_next(
    monkeypatch: pytest.MonkeyPatch,
    sign_in_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    client, _ = sign_in_app
    state, sealed = await _authorize_and_collect(client, next_param="/settings")
    _patch_provider(monkeypatch, id_token=_mint_id_token(email="plain@example.com"))
    client.cookies.set("oauth_state", sealed)
    resp = await client.get(
        f"/api/v1/auth/oauth/google/callback?code=abc&state={state}", follow_redirects=False
    )
    assert resp.headers["location"] == "/settings"
    assert (await client.get("/api/v1/auth/me")).status_code == 200


async def test_a_pending_session_is_not_a_principal_for_the_firewall(
    sign_in_app: tuple[AsyncClient, async_sessionmaker],
) -> None:
    """The tenancy firewall reads sessions the same way: pending is nobody."""
    from starlette.requests import Request  # noqa: PLC0415

    from sane_core.tenancy.middleware import session_principal_source  # noqa: PLC0415

    client, sessionmaker = sign_in_app
    await client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    token = client.cookies.get(SESSION_COOKIE_NAME)
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"cookie", f"{SESSION_COOKIE_NAME}={token}".encode())],
    }
    source = session_principal_source()
    async with sessionmaker() as db:
        assert await source(Request(scope), db) is None


async def test_every_session_creator_goes_through_create_session() -> None:
    """Guard: nothing but create_session makes a Session row.

    Every sign-in method must call ``create_session`` (where the pending
    state is decided); a route that built a ``Session(...)`` itself could
    skip the second step. Scan the package for any other constructor call.
    """
    import ast  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    import sane_core  # noqa: PLC0415

    root = Path(sane_core.__file__).parent
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        if "alembic" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "Session"
            ):
                offenders.append(f"{path.relative_to(root)}:{node.lineno}")
    assert offenders, "create_session should build the Session"
    assert all(o.startswith("auth/service.py:") for o in offenders), offenders


async def test_dev_automation_token_is_a_full_session(
    sign_in_app: tuple[AsyncClient, async_sessionmaker], clock: Clock
) -> None:
    """An admin with two-step done mints a token that is already signed in."""
    from sqlalchemy import update  # noqa: PLC0415

    client, sessionmaker = sign_in_app
    async with sessionmaker() as db:
        await db.execute(update(User).values(is_sane_admin=True))
        await db.commit()
    await client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    await client.post(f"{TS}/verify", json={"code": totp_code(SECRET, clock.step)})
    assert (
        await client.put("/api/v1/dev/config", json={"developer_tools_enabled": True})
    ).status_code == 200
    resp = await client.post("/api/v1/dev/automation-token")
    assert resp.status_code == 201, resp.text
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE_NAME, resp.json()["token"])
    assert (await client.get("/api/v1/auth/me")).status_code == 200
