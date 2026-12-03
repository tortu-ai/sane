"""The one-click demo sign-in and the demo facts on /auth/providers."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.models import Session, User
from sane_core.auth.service import create_user
from sane_core.auth.two_step import is_demo_account, two_step_satisfied
from sane_core.demo import DEMO_SIGN_IN_EMAIL, DemoMark, seed_demo
from sane_core.main import create_app

ORIGIN = {"Origin": "http://localhost:3000"}


def _paths(app) -> set[str]:
    return set(app.openapi()["paths"])


# -- DEMO off: nothing to see ------------------------------------------------------


async def test_demo_off_has_no_demo_sign_in(client: AsyncClient, app) -> None:
    assert "/api/v1/auth/demo" not in _paths(app)
    resp = await client.post("/api/v1/auth/demo", headers=ORIGIN)
    assert resp.status_code in (404, 405)
    assert SESSION_COOKIE_NAME not in resp.cookies


async def test_demo_off_providers_carry_no_demo(client: AsyncClient) -> None:
    body = (await client.get("/api/v1/auth/providers")).json()
    assert body["demo"] is None


async def test_route_refuses_if_demo_is_turned_off_after_build(
    demo_on: None, client: AsyncClient, app, monkeypatch
) -> None:
    """Mounted at build time with DEMO on, it still checks DEMO on every call."""
    from sane_core.config import get_settings  # noqa: PLC0415

    assert "/api/v1/auth/demo" in _paths(app)
    monkeypatch.setenv("DEMO", "false")
    get_settings.cache_clear()
    resp = await client.post("/api/v1/auth/demo", headers=ORIGIN)
    assert resp.status_code == 404
    assert SESSION_COOKIE_NAME not in resp.cookies


# -- DEMO on -----------------------------------------------------------------------


async def test_providers_carry_the_banner_facts(demo_on: None, client: AsyncClient) -> None:
    demo = (await client.get("/api/v1/auth/providers")).json()["demo"]
    assert demo["reset_every_minutes"] == 360
    assert demo["next_reset_at"]


async def test_sign_in_before_the_seed_is_not_ready(demo_on: None, client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/demo", headers=ORIGIN)
    assert resp.status_code == 503
    body = resp.json()
    assert body["error"] == "demo_not_seeded"
    assert "demo seed" in body["hint"]
    assert SESSION_COOKIE_NAME not in resp.cookies


async def test_sign_in_opens_a_session_in_the_demo_group(
    demo_on: None, client: AsyncClient, db_session: AsyncSession
) -> None:
    await seed_demo(db_session)
    await db_session.commit()

    resp = await client.post("/api/v1/auth/demo", headers=ORIGIN)
    assert resp.status_code == 200
    assert resp.json()["email"] == DEMO_SIGN_IN_EMAIL
    assert SESSION_COOKIE_NAME in resp.cookies

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == DEMO_SIGN_IN_EMAIL
    groups = (await client.get("/api/v1/groups")).json()
    assert groups["active_group_id"] == groups["groups"][0]["id"]
    assert groups["groups"][0]["slug"] == "demo"


async def test_sign_in_without_the_demo_group_leaves_none_active(
    demo_on: None, client: AsyncClient, db_session: AsyncSession
) -> None:
    await seed_demo(db_session)
    await db_session.execute(delete(DemoMark).where(DemoMark.kind == "group"))
    await db_session.commit()

    resp = await client.post("/api/v1/auth/demo", headers=ORIGIN)
    assert resp.status_code == 200
    session = (await db_session.execute(select(Session))).scalar_one()
    assert session.active_tenant_id is None


async def test_sign_in_is_rate_limited_with_login(
    demo_on: None, client: AsyncClient, db_session: AsyncSession, monkeypatch
) -> None:
    from sane_core.config import get_settings  # noqa: PLC0415

    monkeypatch.setenv("RATE_LIMIT_LOGIN", "1/minute")
    get_settings.cache_clear()
    await seed_demo(db_session)
    await db_session.commit()
    assert (await client.post("/api/v1/auth/demo", headers=ORIGIN)).status_code == 200
    assert (await client.post("/api/v1/auth/demo", headers=ORIGIN)).status_code == 429


def test_sign_in_route_is_absent_from_an_app_built_with_demo_off() -> None:
    assert "/api/v1/auth/demo" not in _paths(create_app())


# -- two-step sign-in and the shared demo account ------------------------------------


async def test_demo_account_needs_no_two_step_and_cannot_turn_it_on(
    demo_on: None, admins_need_two_step: None, client: AsyncClient, db_session: AsyncSession
) -> None:
    """Everyone shares the demo account, so two-step would lock the next visitor out."""
    await seed_demo(db_session)
    await db_session.commit()
    assert (await client.post("/api/v1/auth/demo", headers=ORIGIN)).status_code == 200
    group = (await client.get("/api/v1/admin/access")).json()["active_group"]

    # An admin-only permission works without two-step for the demo group's admin.
    assert (await client.get(f"/api/v1/groups/{group['id']}/audit")).status_code == 200
    resp = await client.post("/api/v1/auth/two-step/enroll", headers=ORIGIN)
    assert resp.status_code == 409
    assert resp.json()["error"] == "two_step_demo_account"


async def test_other_accounts_on_a_demo_site_still_need_two_step(
    demo_on: None, admins_need_two_step: None, db_session: AsyncSession
) -> None:
    await seed_demo(db_session)
    user = await create_user(db_session, email="someone@example.org")
    demo_user = (
        await db_session.execute(select(User).where(User.email == DEMO_SIGN_IN_EMAIL))
    ).scalar_one()
    assert not await is_demo_account(db_session, user.id)
    assert not await two_step_satisfied(db_session, user_id=user.id)
    assert await two_step_satisfied(db_session, user_id=demo_user.id)
