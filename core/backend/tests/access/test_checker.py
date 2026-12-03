"""Permission checks: membership, role permissions, overrides, super admin, hooks."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access import (
    AccessClashError,
    AccessRegistry,
    CasbinChecker,
    TableChecker,
    check_permission,
    get_permission_checker,
    require_permission,
    reset_access_registry,
    set_permission_checker,
)
from sane_core.auth.service import create_user
from sane_core.database import get_db
from sane_core.tenancy import (
    RolePermissionOverride,
    TenantScope,
    create_group,
    get_tenant_scope,
    set_member_role,
)
from sane_core.tenancy.models import Membership, MembershipStatus


@pytest.fixture(autouse=True)
def _fresh_access() -> None:
    reset_access_registry()
    set_permission_checker(None)
    yield
    reset_access_registry()
    set_permission_checker(None)


async def _group_with_member(db: AsyncSession, role: str = "member") -> tuple[str, str, str]:
    """Return (group_id, admin_id, member_id)."""
    admin = await create_user(db, email="admin@example.com", password="x" * 12)
    member = await create_user(db, email="member@example.com", password="x" * 12)
    group = await create_group(db, owner=admin, slug="team")
    db.add(
        Membership(
            user_id=member.id, tenant_id=group.id, role_key=role, status=MembershipStatus.APPROVED
        )
    )
    await db.flush()
    return group.id, admin.id, member.id


@pytest.mark.asvs("V8.2.1")
async def test_roles_decide(db_session: AsyncSession) -> None:
    group, admin, member = await _group_with_member(db_session)

    async def can(user: str, perm: str) -> bool:
        return await check_permission(db_session, user_id=user, tenant_id=group, permission=perm)

    assert await can(admin, "members.manage")
    assert await can(member, "members.view")
    assert not await can(member, "members.invite")
    await set_member_role(db_session, tenant_id=group, user_id=member, role_key="viewer")
    assert not await can(member, "members.view")


@pytest.mark.asvs("V8.2.1")
@pytest.mark.isolation
async def test_non_members_and_other_statuses_are_refused(db_session: AsyncSession) -> None:
    group, _, member = await _group_with_member(db_session)
    stranger = await create_user(db_session, email="x@example.com", password="x" * 12)
    assert not await check_permission(
        db_session, user_id=stranger.id, tenant_id=group, permission="group.view"
    )
    db_session.add(
        Membership(
            user_id=stranger.id,
            tenant_id=group,
            role_key="admin",
            status=MembershipStatus.PENDING,
        )
    )
    await db_session.flush()
    assert not await check_permission(
        db_session, user_id=stranger.id, tenant_id=group, permission="group.view"
    )
    assert member


async def test_super_admin_may_do_anything(db_session: AsyncSession) -> None:
    group, _, _ = await _group_with_member(db_session)
    assert await check_permission(
        db_session,
        user_id="nobody",
        tenant_id=group,
        permission="members.manage",
        is_sane_admin=True,
    )


@pytest.mark.asvs("V8.2.1")
async def test_unknown_permission_raises(db_session: AsyncSession) -> None:
    with pytest.raises(AccessClashError, match="isn't registered"):
        await check_permission(db_session, user_id="u", tenant_id="g", permission="typo")


async def test_overrides_apply_only_when_the_app_allows_them(db_session: AsyncSession) -> None:
    group, _, member = await _group_with_member(db_session)
    db_session.add_all(
        [
            RolePermissionOverride(
                tenant_id=group, role_key="member", permission="members.invite", allowed=True
            ),
            RolePermissionOverride(
                tenant_id=group, role_key="member", permission="members.view", allowed=False
            ),
        ]
    )
    await db_session.flush()

    async def can(perm: str) -> bool:
        return await check_permission(db_session, user_id=member, tenant_id=group, permission=perm)

    assert not await can("members.invite")  # overrides off by default
    reset_access_registry(AccessRegistry.with_sane_defaults(allow_group_overrides=True))
    assert await can("members.invite")
    assert not await can("members.view")
    assert await can("group.view")  # no override: the role's own permissions


async def test_role_missing_from_registry_is_refused(db_session: AsyncSession) -> None:
    group, _, member = await _group_with_member(db_session)
    registry = AccessRegistry()
    registry.add_permission("group.view", owner="sane")
    assert not await TableChecker(registry).allowed(
        db_session, user_id=member, tenant_id=group, permission="group.view"
    )


class _Enforcer:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str]] = []

    def enforce(self, user_id: str, tenant_id: str, permission: str) -> bool:
        self.asked.append((user_id, tenant_id, permission))
        return permission == "members.invite"


async def test_casbin_hook(db_session: AsyncSession) -> None:
    group, _, member = await _group_with_member(db_session)
    stranger = await create_user(db_session, email="x@example.com", password="x" * 12)
    enforcer = _Enforcer()
    set_permission_checker(CasbinChecker(enforcer))
    assert isinstance(get_permission_checker(), CasbinChecker)

    assert await check_permission(
        db_session, user_id=member, tenant_id=group, permission="members.invite"
    )
    assert not await check_permission(
        db_session, user_id=member, tenant_id=group, permission="group.view"
    )
    # Not a member: refused before the enforcer is asked.
    assert not await check_permission(
        db_session, user_id=stranger.id, tenant_id=group, permission="members.invite"
    )
    assert enforcer.asked == [
        (member, group, "members.invite"),
        (member, group, "group.view"),
    ]
    set_permission_checker(None)
    assert isinstance(get_permission_checker(), TableChecker)


def test_require_permission_checks_the_name_up_front() -> None:
    with pytest.raises(AccessClashError):
        require_permission("typo")


async def test_require_permission_dependency(db_session: AsyncSession) -> None:
    group, admin, member = await _group_with_member(db_session)
    await db_session.commit()
    caller = {"user_id": member}

    async def _scope() -> TenantScope:
        return TenantScope(user_id=caller["user_id"], tenant_id=group, persona_id="p")

    async def _db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app = FastAPI()

    @app.post("/invite")
    async def invite(scope: TenantScope = Depends(require_permission("members.invite"))) -> dict:
        return {"by": scope.user_id}

    app.dependency_overrides[get_tenant_scope] = _scope
    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        refused = await client.post("/invite")
        caller["user_id"] = admin
        allowed = await client.post("/invite")
    assert refused.status_code == 403
    assert "members.invite" in refused.json()["detail"]
    assert allowed.status_code == 200
    assert allowed.json() == {"by": admin}
