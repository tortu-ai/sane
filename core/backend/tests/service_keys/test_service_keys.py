"""Service keys: issued once, stored hashed, scoped by permission, owner and time."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import APIRouter, Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.access import AccessClashError, AccessRegistry, reset_access_registry
from sane_core.auth.service import create_user
from sane_core.database import get_db
from sane_core.errors import NotFoundError, ValidationError, register_exception_handlers
from sane_core.service_keys import (
    GROUP_HEADER,
    ServiceKeyForbiddenError,
    ServiceKeyOwner,
    ServicePrincipal,
    authenticate_service_key,
    check_service_permission,
    issue_service_key,
    list_service_keys,
    require_service_permission,
    revoke_service_key,
)
from sane_core.service_keys.service import hash_service_key
from sane_core.tenancy.models import Tenant

HELM = ServiceKeyOwner.app("helm")


@pytest.fixture(autouse=True)
def _registry() -> None:
    registry = AccessRegistry.with_sane_defaults()
    registry.add_permission("helm.sync", owner="helm")
    registry.add_permission("helm.admin", owner="helm")
    reset_access_registry(registry)
    yield
    reset_access_registry()


async def _group(db: AsyncSession, slug: str) -> Tenant:
    group = Tenant(slug=slug)
    db.add(group)
    await db.flush()
    return group


async def test_issued_key_is_shown_once_and_stored_hashed(db_session: AsyncSession) -> None:
    admin = await create_user(db_session, email="admin@example.com", password="x" * 12)
    issued = await issue_service_key(
        db_session,
        owner=HELM,
        name=" Helm sync ",
        permissions=["helm.sync", "group.view", "helm.sync"],
        created_by=admin,
    )
    key = issued.key
    assert issued.raw_key.startswith(f"sane_{key.prefix}_")
    assert len(key.prefix) == 12
    assert key.key_hash == hash_service_key(issued.raw_key)
    assert issued.raw_key not in (key.key_hash, key.prefix)
    assert (key.name, key.permissions, key.created_by_id) == (
        "Helm sync",
        ["group.view", "helm.sync"],
        admin.id,
    )
    assert "helm" in repr(key) and issued.raw_key not in repr(key)

    found = await authenticate_service_key(db_session, f"  {issued.raw_key} ")
    assert found is key and key.last_used_at is not None


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not-a-key",
        "sane_abc_secret",
        "sane_ABCDEF012345_secret",
        "sane_0123456789ab_",
        "other_0123456789ab_secret",
        "sane_0123456789ab_wrong-secret",
    ],
)
async def test_bad_keys_do_not_authenticate(db_session: AsyncSession, raw: str) -> None:
    await issue_service_key(db_session, owner=HELM, name="k", permissions=["helm.sync"])
    assert await authenticate_service_key(db_session, raw) is None


async def test_wrong_secret_with_a_real_prefix_is_refused(db_session: AsyncSession) -> None:
    issued = await issue_service_key(db_session, owner=HELM, name="k", permissions=["helm.sync"])
    forged = f"sane_{issued.key.prefix}_not-the-secret"
    assert await authenticate_service_key(db_session, forged) is None


async def test_revoked_and_expired_keys_stop_working(db_session: AsyncSession) -> None:
    soon = datetime.now(UTC) + timedelta(hours=1)
    revoked = await issue_service_key(db_session, owner=HELM, name="a", permissions=["helm.sync"])
    expiring = await issue_service_key(
        db_session, owner=HELM, name="b", permissions=["helm.sync"], expires_at=soon
    )
    assert await authenticate_service_key(db_session, expiring.raw_key) is not None
    assert expiring.key.is_usable(now=soon + timedelta(seconds=1)) is False

    first = await revoke_service_key(db_session, owner=HELM, key_id=revoked.key.id)
    when = first.revoked_at
    await revoke_service_key(db_session, owner=HELM, key_id=revoked.key.id)
    assert revoked.key.revoked_at == when
    assert await authenticate_service_key(db_session, revoked.raw_key) is None

    expiring.key.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.flush()
    await db_session.refresh(expiring.key)  # read back as Postgres stores it
    assert await authenticate_service_key(db_session, expiring.raw_key) is None

    with pytest.raises(NotFoundError):
        await revoke_service_key(db_session, owner=ServiceKeyOwner.app("other"), key_id=first.id)
    with pytest.raises(NotFoundError):
        await revoke_service_key(db_session, owner=HELM, key_id="missing")


async def test_issue_checks_its_input(db_session: AsyncSession) -> None:
    with pytest.raises(AccessClashError, match=r"helm\.nope"):
        await issue_service_key(db_session, owner=HELM, name="k", permissions=["helm.nope"])
    with pytest.raises(ValidationError, match="at least one permission"):
        await issue_service_key(db_session, owner=HELM, name="k", permissions=[])
    with pytest.raises(ValidationError, match="needs a name"):
        await issue_service_key(db_session, owner=HELM, name=" ", permissions=["helm.sync"])
    with pytest.raises(ValidationError, match="app's id"):
        await issue_service_key(
            db_session, owner=ServiceKeyOwner.app(" "), name="k", permissions=["helm.sync"]
        )
    with pytest.raises(NotFoundError):
        await issue_service_key(
            db_session, owner=ServiceKeyOwner.group("nope"), name="k", permissions=["group.view"]
        )
    with pytest.raises(ValidationError, match="time-zone aware"):
        await issue_service_key(
            db_session,
            owner=HELM,
            name="k",
            permissions=["helm.sync"],
            expires_at=datetime(2030, 1, 1),
        )


@pytest.mark.isolation
async def test_listing_is_per_owner(db_session: AsyncSession) -> None:
    group = await _group(db_session, "family")
    mine = ServiceKeyOwner.group(group.id)
    a = await issue_service_key(db_session, owner=mine, name="a", permissions=["group.view"])
    await issue_service_key(db_session, owner=HELM, name="b", permissions=["helm.sync"])
    assert [k.id for k in await list_service_keys(db_session, owner=mine)] == [a.key.id]


@pytest.mark.isolation
async def test_permission_check(db_session: AsyncSession) -> None:
    family = await _group(db_session, "family")
    work = await _group(db_session, "work")
    app_key = (
        await issue_service_key(db_session, owner=HELM, name="a", permissions=["helm.sync"])
    ).key
    group_key = (
        await issue_service_key(
            db_session,
            owner=ServiceKeyOwner.group(family.id),
            name="g",
            permissions=["group.view"],
        )
    ).key

    principal = check_service_permission(app_key, permission="helm.sync", tenant_id=work.id)
    assert (principal.owner_id, principal.tenant_id) == ("helm", work.id)
    assert (
        check_service_permission(app_key, permission="helm.sync", tenant_id=None).tenant_id is None
    )
    with pytest.raises(ServiceKeyForbiddenError):
        check_service_permission(app_key, permission="helm.admin", tenant_id=None)
    with pytest.raises(AccessClashError):
        check_service_permission(app_key, permission="helm.typo", tenant_id=None)

    own = check_service_permission(group_key, permission="group.view", tenant_id=None)
    assert own.tenant_id == family.id
    with pytest.raises(ServiceKeyForbiddenError, match="another group"):
        check_service_permission(group_key, permission="group.view", tenant_id=work.id)


@pytest.mark.isolation
async def test_a_deleted_groups_key_stops_working(db_session: AsyncSession) -> None:
    group = await _group(db_session, "family")
    issued = await issue_service_key(
        db_session, owner=ServiceKeyOwner.group(group.id), name="g", permissions=["group.view"]
    )
    await db_session.delete(group)
    await db_session.flush()
    assert await authenticate_service_key(db_session, issued.raw_key) is None


# -- the FastAPI dependency ----------------------------------------------------


@pytest.fixture
async def key_client(db_engine) -> AsyncGenerator[AsyncClient, None]:
    sessionmaker = async_sessionmaker(db_engine, expire_on_commit=False)

    async def _db() -> AsyncGenerator[AsyncSession, None]:
        async with sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    router = APIRouter()

    @router.get("/sync")
    async def sync(
        principal: ServicePrincipal = Depends(require_service_permission("helm.sync")),
    ) -> dict:
        return {"owner": principal.owner_id, "group": principal.tenant_id}

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.isolation
async def test_dependency_authenticates_and_checks(
    key_client: AsyncClient, db_session: AsyncSession
) -> None:
    group = await _group(db_session, "family")
    good = await issue_service_key(db_session, owner=HELM, name="a", permissions=["helm.sync"])
    weak = await issue_service_key(db_session, owner=HELM, name="b", permissions=["helm.admin"])
    await db_session.commit()

    ok = await key_client.get("/sync", headers={"Authorization": f"Bearer {good.raw_key}"})
    assert ok.status_code == 200 and ok.json() == {"owner": "helm", "group": None}
    in_group = await key_client.get(
        "/sync", headers={"Authorization": f"bearer {good.raw_key}", GROUP_HEADER: group.id}
    )
    assert in_group.json() == {"owner": "helm", "group": group.id}

    for headers in (
        {},
        {"Authorization": good.raw_key},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer sane_0123456789ab_nope"},
    ):
        refused = await key_client.get("/sync", headers=headers)
        assert refused.status_code == 401
        assert refused.json()["error"] == "service_key_invalid"

    forbidden = await key_client.get("/sync", headers={"Authorization": f"Bearer {weak.raw_key}"})
    assert forbidden.status_code == 403
    nowhere = await key_client.get(
        "/sync", headers={"Authorization": f"Bearer {good.raw_key}", GROUP_HEADER: "nope"}
    )
    assert nowhere.status_code == 403


def test_dependency_refuses_an_unregistered_permission() -> None:
    with pytest.raises(AccessClashError):
        require_service_permission("helm.typo")
