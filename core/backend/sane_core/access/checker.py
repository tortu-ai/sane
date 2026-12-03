# SPDX-License-Identifier: Apache-2.0
"""Permission checks: may this user do this in this group?

:func:`check_permission` is the one call apps make. It answers yes for a Sane
super admin, and otherwise asks the install's :class:`PermissionChecker`.

It is also where admins must have two-step sign-in (while
``TWO_STEP_REQUIRED_FOR_ADMINS`` is on): a super admin's "yes to everything"
needs it, and so does any admin-only permission (registered with
``admin=True``), whoever holds it. Without it the check raises
:class:`~sane_core.auth.two_step.TwoStepSetupRequiredError` (403
``two_step_setup_required``) rather than answering no, so the screens can
send the person to turn it on.

The default checker, :class:`TableChecker`, reads the user's approved
membership, takes their role's permissions from the registry, and applies any
per-group override when the registry allows them.

:class:`CasbinChecker` is the hook for a policy engine such as pycasbin. Sane
doesn't depend on casbin: an app that wants it installs it, builds an
enforcer, and passes it in. The enforcer is asked
``enforce(user_id, group_id, permission)``.
"""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access.registry import AccessClashError, AccessRegistry, get_access_registry
from sane_core.auth.two_step import (
    TwoStepSetupRequiredError,
    require_admin_two_step,
    two_step_satisfied,
)
from sane_core.tenancy.models import Membership, MembershipStatus, RolePermissionOverride


class PermissionChecker(Protocol):
    async def allowed(
        self, session: AsyncSession, *, user_id: str, tenant_id: str, permission: str
    ) -> bool: ...


async def approved_role(session: AsyncSession, *, user_id: str, tenant_id: str) -> str | None:
    """The user's role in the group, or ``None`` if they aren't an approved member."""
    result = await session.execute(
        select(Membership.role_key).where(
            Membership.user_id == user_id,
            Membership.tenant_id == tenant_id,
            Membership.status == MembershipStatus.APPROVED,
        )
    )
    return result.scalar_one_or_none()


class TableChecker:
    """Membership + role permissions from the registry + per-group overrides."""

    def __init__(self, registry: AccessRegistry | None = None) -> None:
        self._registry = registry

    @property
    def registry(self) -> AccessRegistry:
        return self._registry or get_access_registry()

    async def allowed(
        self, session: AsyncSession, *, user_id: str, tenant_id: str, permission: str
    ) -> bool:
        role_key = await approved_role(session, user_id=user_id, tenant_id=tenant_id)
        if role_key is None or not self.registry.has_role(role_key):
            return False
        if self.registry.allow_group_overrides:
            result = await session.execute(
                select(RolePermissionOverride.allowed).where(
                    RolePermissionOverride.tenant_id == tenant_id,
                    RolePermissionOverride.role_key == role_key,
                    RolePermissionOverride.permission == permission,
                )
            )
            override = result.scalar_one_or_none()
            if override is not None:
                return override
        return permission in self.registry.role_permissions(role_key)


class CasbinChecker:
    """Hand permission checks to a policy engine (a pycasbin ``Enforcer``).

    Membership still matters: a user who isn't an approved member of the group
    is refused before the enforcer is asked.
    """

    def __init__(self, enforcer: Any) -> None:
        self._enforcer = enforcer

    async def allowed(
        self, session: AsyncSession, *, user_id: str, tenant_id: str, permission: str
    ) -> bool:
        if await approved_role(session, user_id=user_id, tenant_id=tenant_id) is None:
            return False
        return bool(self._enforcer.enforce(user_id, tenant_id, permission))


class _State:
    checker: PermissionChecker | None = None


def get_permission_checker() -> PermissionChecker:
    if _State.checker is None:
        _State.checker = TableChecker()
    return _State.checker


def set_permission_checker(checker: PermissionChecker | None) -> None:
    """Use *checker* for this install (``None`` goes back to :class:`TableChecker`)."""
    _State.checker = checker


async def check_permission(
    session: AsyncSession,
    *,
    user_id: str,
    tenant_id: str,
    permission: str,
    is_sane_admin: bool = False,
    checker: PermissionChecker | None = None,
) -> bool:
    """Whether the user may do *permission* in the group.

    An unregistered permission is a programming error and raises, so a typo
    can't silently deny (or, with a custom checker, allow) everything.

    Raises :class:`TwoStepSetupRequiredError` when the answer would be yes
    only through admin power the user may not use yet: a super admin without
    two-step asking for something their own role doesn't give them, or
    anyone without two-step using an admin-only permission.
    """
    registry = get_access_registry()
    if not registry.has_permission(permission):
        raise AccessClashError(f"Permission {permission!r} isn't registered.")
    if is_sane_admin and await two_step_satisfied(session, user_id=user_id):
        return True
    allowed = await (checker or get_permission_checker()).allowed(
        session, user_id=user_id, tenant_id=tenant_id, permission=permission
    )
    if is_sane_admin and not allowed:
        # Only the super-admin power would allow it, and that needs two-step.
        raise TwoStepSetupRequiredError
    if allowed and registry.is_admin_permission(permission):
        await require_admin_two_step(session, user_id=user_id)
    return allowed
