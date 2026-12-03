# SPDX-License-Identifier: Apache-2.0
"""FastAPI dependency: authenticate a request by service key and check a permission."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header

from sane_core.access.registry import AccessClashError, get_access_registry
from sane_core.deps import DbSession
from sane_core.service_keys.models import ServiceKeyOwnerKind
from sane_core.service_keys.service import (
    ServiceKeyForbiddenError,
    ServiceKeyInvalidError,
    ServicePrincipal,
    authenticate_service_key,
    check_service_permission,
)
from sane_core.tenancy.middleware import GROUP_HEADER
from sane_core.tenancy.models import Tenant

__all__ = ["GROUP_HEADER", "require_service_permission"]


def _bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def require_service_permission(permission: str) -> Callable[..., Awaitable[ServicePrincipal]]:
    """A dependency that returns the calling key's principal, or refuses.

    The key comes in ``Authorization: Bearer sane_...``. A missing, unknown,
    revoked or expired key is a 401 (``service_key_invalid``); a key without
    *permission*, or a group's key used for another group, is a 403. An
    app-owned key may name the group it works in with the ``X-Sane-Group``
    header; a group's key always works in its own group. Mount these routes
    outside the tenancy firewall's session-scoped prefixes::

        @router.get("/sync", dependencies=[Depends(require_service_permission("helm.sync"))])
    """
    if not get_access_registry().has_permission(permission):
        raise AccessClashError(f"Permission {permission!r} isn't registered.")

    async def _dependency(
        db: DbSession,
        authorization: Annotated[str | None, Header()] = None,
        group: Annotated[str | None, Header(alias=GROUP_HEADER)] = None,
    ) -> ServicePrincipal:
        raw_key = _bearer(authorization)
        key = await authenticate_service_key(db, raw_key) if raw_key else None
        if key is None:
            raise ServiceKeyInvalidError
        if (
            group
            and key.owner_kind == ServiceKeyOwnerKind.APP
            and await db.get(Tenant, group) is None
        ):
            raise ServiceKeyForbiddenError(key="sane.error.group_not_found")
        return check_service_permission(key, permission=permission, tenant_id=group or None)

    return _dependency
