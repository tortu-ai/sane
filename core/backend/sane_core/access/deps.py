# SPDX-License-Identifier: Apache-2.0
"""FastAPI dependencies: refuse a request unless the caller has a permission,
or unless the caller is a Sane super admin."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status

from sane_core.access.checker import check_permission
from sane_core.access.registry import AccessClashError, get_access_registry
from sane_core.auth.deps import CurrentUser
from sane_core.auth.models import User
from sane_core.auth.two_step import require_admin_two_step
from sane_core.deps import DbSession
from sane_core.errors import AuthzError
from sane_core.tenancy.scope import TenantScope, get_tenant_scope


def require_permission(permission: str) -> Callable[..., Awaitable[TenantScope]]:
    """A dependency that returns the caller's scope, or answers 403.

    Use it on a route inside the tenancy firewall's scoped prefixes::

        @router.post("/things", dependencies=[Depends(require_permission("app.things.edit"))])
    """
    if not get_access_registry().has_permission(permission):
        raise AccessClashError(f"Permission {permission!r} isn't registered.")

    async def _dependency(
        db: DbSession, scope: TenantScope = Depends(get_tenant_scope)
    ) -> TenantScope:
        if not await check_permission(
            db,
            user_id=scope.user_id,
            tenant_id=scope.tenant_id,
            permission=permission,
            is_sane_admin=scope.is_sane_admin,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You don't have permission to do this ({permission}).",
            )
        return scope

    return _dependency


class SaneAdminRequiredError(AuthzError):
    """Only a Sane super admin may do this (403 ``admin_required``)."""

    slug = "admin_required"

    def __init__(self) -> None:
        super().__init__(key="sane.error.admin_required")


async def require_sane_admin(user: CurrentUser, db: DbSession) -> User:
    """A dependency that returns the signed-in user if they are a Sane super admin.

    Anyone else signed in gets 403 ``admin_required``; no session is 401. A
    super admin without two-step sign-in (while ``TWO_STEP_REQUIRED_FOR_ADMINS``
    is on) gets 403 ``two_step_setup_required``, which tells the screens to
    send them to turn it on.
    For instance-wide routes that belong to no group (the admin pages'
    user list, translation overrides), where :func:`require_permission`
    doesn't apply::

        @router.get("/users")
        async def list_users(admin: SaneAdmin): ...
    """
    if not user.is_sane_admin:
        raise SaneAdminRequiredError
    await require_admin_two_step(db, user_id=user.id)
    return user


SaneAdmin = Annotated[User, Depends(require_sane_admin)]
"""Type alias for admin-only routes: ``async def route(admin: SaneAdmin): ...``"""
