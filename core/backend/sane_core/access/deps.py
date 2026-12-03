# SPDX-License-Identifier: Apache-2.0
"""FastAPI dependency: refuse a request unless the caller has a permission."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, status

from sane_core.access.checker import check_permission
from sane_core.access.registry import AccessClashError, get_access_registry
from sane_core.deps import DbSession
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
