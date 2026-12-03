"""Headers can't pick a group: not for a session, and only within the rules for a key.

* Behind the tenancy firewall, a signed-in session works in its active group.
  A request that names another group in ``X-Sane-Group`` is refused
  (``group_forbidden``), never served from either group.
* A group's service key works only in its own group; naming another in
  ``X-Sane-Group`` is refused.
* An app's service key may name any group that exists (DATA_MODEL.md,
  "Service keys"); a group that doesn't exist is refused.
* ``X-Forwarded-For`` and friends change none of this.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable

import pytest
from fastapi import APIRouter, Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.deps import SESSION_COOKIE_NAME
from sane_core.auth.service import create_session, create_user
from sane_core.database import get_db
from sane_core.errors import register_exception_handlers
from sane_core.service_keys import (
    GROUP_HEADER,
    ServiceKeyOwner,
    ServicePrincipal,
    issue_service_key,
    require_service_permission,
)
from sane_core.tenancy import (
    Persona,
    TenancyMiddleware,
    TenantScopeDep,
    UserActivePersona,
    accept_invite,
    create_invite,
    session_principal_source,
)

from .conftest import World

FORWARDED = {
    "X-Forwarded-For": "127.0.0.1",
    "X-Real-IP": "127.0.0.1",
    "Forwarded": "for=127.0.0.1",
}


# -- the firewall ---------------------------------------------------------------


async def _personas(world: World) -> None:
    """One active persona each for ada (alpha) and bob (bravo)."""
    async with world.maker() as db:
        for name, group in (("ada", world.alpha), ("bob", world.bravo)):
            db.add(
                Persona(
                    persona_id=f"{name}-p",
                    tenant_id=group.id,
                    display_name=name,
                    provenance="primary",
                )
            )
        await db.flush()
        for name in ("ada", "bob"):
            db.add(UserActivePersona(user_id=world.uid(name), active_persona_id=f"{name}-p"))
        await db.commit()


@pytest.fixture
async def firewall(world: World) -> AsyncGenerator[Callable[..., AsyncClient], None]:
    """``firewall(token=None, key=None)`` -> a client of a firewall-scoped app."""
    await _personas(world)
    router = APIRouter()

    @router.get("/scoped/whoami")
    async def whoami(scope: TenantScopeDep) -> dict:
        return {"tenant_id": scope.tenant_id, "persona_id": scope.persona_id}

    @router.get("/open/ping")
    async def ping() -> dict:
        return {"ok": True}

    app = FastAPI()
    app.add_middleware(
        TenancyMiddleware,
        principal_source=session_principal_source(),
        scoped_prefixes=("/scoped", "/open"),
        exempt_prefixes=("/open",),
        sessionmaker_provider=lambda: world.maker,
    )
    app.include_router(router)
    clients: list[AsyncClient] = []

    def _client(token: str | None = None, key: str | None = None) -> AsyncClient:
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={SESSION_COOKIE_NAME: token} if token else {},
            headers={"Authorization": f"Bearer {key}"} if key else {},
        )
        clients.append(client)
        return client

    yield _client
    for client in clients:
        await client.aclose()


async def test_session_works_in_its_own_group(world: World, firewall) -> None:
    client = firewall(world.tokens["ada"])
    for headers in ({}, {GROUP_HEADER: world.alpha.id}, FORWARDED):
        resp = await client.get("/scoped/whoami", headers=headers)
        assert resp.status_code == 200, headers
        assert resp.json() == {"tenant_id": world.alpha.id, "persona_id": "ada-p"}


@pytest.mark.parametrize("path", ["/scoped/whoami", "/open/ping"])
async def test_session_naming_another_group_is_refused(world: World, firewall, path: str) -> None:
    client = firewall(world.tokens["ada"])
    for target in (world.bravo.id, "no-such-group"):
        for extra in ({}, FORWARDED, {"X-Active-Persona": "bob-p"}):
            resp = await client.get(path, headers={GROUP_HEADER: target, **extra})
            assert resp.status_code == 403, (target, extra)
            assert resp.json()["error"] == "group_forbidden"
            assert world.bravo.id not in resp.text.replace(target, "")


async def test_borrowing_another_groups_persona_is_refused(world: World, firewall) -> None:
    client = firewall(world.tokens["ada"])
    for extra in ({}, FORWARDED, {"X-Tenant-Id": world.bravo.id}):
        resp = await client.get("/scoped/whoami", headers={"X-Active-Persona": "bob-p", **extra})
        assert resp.status_code == 403
        assert resp.json()["error"] == "persona_forbidden"


async def test_header_cannot_pick_between_two_groups(world: World, firewall) -> None:
    """In two groups with none picked, the header doesn't pick one; the session does."""
    async with world.maker() as db:
        zoe = await create_user(db, email="zoe@example.com")
        for group, owner in ((world.alpha, "ada"), (world.bravo, "bob")):
            issued = await create_invite(
                db,
                tenant_id=group.id,
                email=zoe.email,
                role_key="member",
                invited_by=world.users[owner],
            )
            await accept_invite(db, raw_token=issued.raw_token, user=zoe)
        _, token = await create_session(db, user=zoe)
        await db.commit()

    client = firewall(token)
    resp = await client.get("/scoped/whoami")
    assert resp.json()["error"] == "group_required"
    resp = await client.get("/scoped/whoami", headers={GROUP_HEADER: world.bravo.id})
    assert resp.status_code == 403
    assert resp.json()["error"] == "group_forbidden"


async def test_removed_or_deleted_people_get_nothing(world: World, firewall) -> None:
    for name in ("kate", "liam", "dave"):
        for headers in ({}, {GROUP_HEADER: world.bravo.id}, FORWARDED):
            resp = await firewall(world.tokens[name]).get("/scoped/whoami", headers=headers)
            assert resp.status_code == 403, (name, headers)
            assert world.bravo.id not in resp.text.replace(headers.get(GROUP_HEADER, "@"), "")


async def test_a_service_key_is_not_a_session(world: World, firewall) -> None:
    client = firewall(key=world.alpha_key)
    for headers in ({}, {GROUP_HEADER: world.alpha.id}, FORWARDED):
        resp = await client.get("/scoped/whoami", headers=headers)
        assert resp.status_code == 403
        assert resp.json()["error"] == "persona_required"


# -- service keys ----------------------------------------------------------------


@pytest.fixture
async def key_client(world: World) -> AsyncGenerator[AsyncClient, None]:
    """An app with one route taken by service key (``group.view``)."""

    async def _db() -> AsyncGenerator[AsyncSession, None]:
        async with world.maker() as session:
            yield session
            await session.commit()

    router = APIRouter()

    @router.get("/sync")
    async def sync(
        principal: ServicePrincipal = Depends(require_service_permission("group.view")),
    ) -> dict:
        return {"owner": principal.owner_id, "group": principal.tenant_id}

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


def _bearer(key: str, **headers: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}", **headers}


async def test_group_key_works_only_in_its_group(world: World, key_client: AsyncClient) -> None:
    for extra in ({}, {GROUP_HEADER: world.alpha.id}, FORWARDED):
        resp = await key_client.get("/sync", headers=_bearer(world.alpha_key, **extra))
        assert resp.status_code == 200, extra
        assert resp.json() == {"owner": world.alpha.id, "group": world.alpha.id}


async def test_group_key_naming_another_group_is_refused(
    world: World, key_client: AsyncClient
) -> None:
    for target in (world.bravo.id, "no-such-group"):
        for extra in ({}, FORWARDED, {"X-Tenant-Id": world.bravo.id}):
            resp = await key_client.get(
                "/sync", headers=_bearer(world.alpha_key, **{GROUP_HEADER: target}, **extra)
            )
            assert resp.status_code == 403, (target, extra)
            assert resp.json()["error"] == "not_allowed"
    # A session cookie of bravo's admin alongside doesn't widen the key.
    key_client.cookies.set(SESSION_COOKIE_NAME, world.tokens["bob"])
    resp = await key_client.get(
        "/sync", headers=_bearer(world.alpha_key, **{GROUP_HEADER: world.bravo.id})
    )
    assert resp.status_code == 403


async def test_app_key_names_groups_by_the_rules(world: World, key_client: AsyncClient) -> None:
    async with world.maker() as db:
        issued = await issue_service_key(
            db, owner=ServiceKeyOwner.app("helm"), name="helm", permissions=["group.view"]
        )
        await db.commit()
    key = issued.raw_key

    resp = await key_client.get("/sync", headers=_bearer(key))
    assert resp.json() == {"owner": "helm", "group": None}
    for group in (world.alpha.id, world.bravo.id):
        resp = await key_client.get("/sync", headers=_bearer(key, **{GROUP_HEADER: group}))
        assert resp.json() == {"owner": "helm", "group": group}
    resp = await key_client.get(
        "/sync", headers=_bearer(key, **{GROUP_HEADER: "no-such-group"}, **FORWARDED)
    )
    assert resp.status_code == 403


async def test_no_key_or_a_session_alone_is_not_a_key(
    world: World, key_client: AsyncClient
) -> None:
    for extra in ({}, {GROUP_HEADER: world.bravo.id}, FORWARDED):
        assert (await key_client.get("/sync", headers=extra)).status_code == 401
    key_client.cookies.set(SESSION_COOKIE_NAME, world.tokens["bob"])
    resp = await key_client.get("/sync", headers={GROUP_HEADER: world.bravo.id})
    assert resp.status_code == 401
    assert resp.json()["error"] == "service_key_invalid"
