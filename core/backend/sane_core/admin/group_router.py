# SPDX-License-Identifier: Apache-2.0
"""A group's audit log and service keys, mounted at ``/api/v1/groups``.

| Route | Needs | Does |
|---|---|---|
| ``GET /{group_id}/audit`` | ``audit.view`` | the group's audit rows (``tenant_id`` is the group) |
| ``GET /{group_id}/service-keys`` | ``service_keys.manage`` | the group's keys |
| ``POST /{group_id}/service-keys`` | ``service_keys.manage`` | issue a group key; the whole key comes back once |
| ``POST /{group_id}/service-keys/{key_id}/revoke`` | ``service_keys.manage`` | revoke one of the group's keys |

The permission is checked in the path's group by
:func:`sane_core.tenancy.router.require_group_permission`, so someone outside
the group gets ``group_not_found`` (404) and a member without the permission
a 403. Every read is narrowed to the path's group in SQL. A Sane super admin
may do all of it. A group key may carry only permissions the issuer holds in
that group, so issuing one never widens what the issuer can do.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from sane_core.access.checker import check_permission
from sane_core.access.registry import get_access_registry
from sane_core.admin import service as svc
from sane_core.admin.keys import issue_key_over_http
from sane_core.admin.router import Limit, Offset
from sane_core.admin.schemas import (
    AuditEventOut,
    PageOut,
    ServiceKeyCreate,
    ServiceKeyIssued,
    ServiceKeyOut,
    as_utc,
)
from sane_core.deps import DbSession
from sane_core.errors import AuthzError
from sane_core.service_keys import ServiceKeyOwner, revoke_service_key
from sane_core.service_keys.models import ServiceKeyOwnerKind
from sane_core.tenancy.router import GroupAccess, require_group_permission

router = APIRouter()

AuditAccess = Annotated[GroupAccess, Depends(require_group_permission("audit.view"))]
KeysAccess = Annotated[GroupAccess, Depends(require_group_permission("service_keys.manage"))]


@router.get("/{group_id}/audit", response_model=PageOut[AuditEventOut])
async def list_group_audit(
    *,
    access: AuditAccess,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=100)] = None,
    actor: Annotated[str | None, Query(max_length=255)] = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: Limit = svc.DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
) -> PageOut[AuditEventOut]:
    """The group's audit rows, newest first, with the same filters as ``/admin/audit``."""
    page = await svc.list_audit_events(
        db,
        tenant_id=access.group.id,
        action=action,
        actor=actor,
        since=as_utc(since),
        until=as_utc(until),
        limit=limit,
        offset=offset,
    )
    return PageOut(
        items=[AuditEventOut.of(r) for r in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{group_id}/service-keys", response_model=PageOut[ServiceKeyOut])
async def list_group_keys(
    access: KeysAccess,
    db: DbSession,
    limit: Limit = svc.DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
) -> PageOut[ServiceKeyOut]:
    page = await svc.list_service_keys_page(
        db,
        owner_kind=ServiceKeyOwnerKind.GROUP,
        owner_id=access.group.id,
        limit=limit,
        offset=offset,
    )
    return PageOut(
        items=[ServiceKeyOut.of(k) for k in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{group_id}/service-keys",
    response_model=ServiceKeyIssued,
    status_code=status.HTTP_201_CREATED,
)
async def issue_group_key(
    body: ServiceKeyCreate, access: KeysAccess, db: DbSession
) -> ServiceKeyIssued:
    """Issue a key that works only in this group. The whole key is in this answer only."""
    registry = get_access_registry()
    for permission in sorted(set(body.permissions)):
        if registry.has_permission(permission) and not await check_permission(
            db,
            user_id=access.user.id,
            tenant_id=access.group.id,
            permission=permission,
            is_sane_admin=access.user.is_sane_admin,
        ):
            raise AuthzError(
                f"You can't give a key a permission you don't hold here ({permission})."
            )
    return await issue_key_over_http(
        db, owner=ServiceKeyOwner.group(access.group.id), body=body, issued_by=access.user
    )


@router.post("/{group_id}/service-keys/{key_id}/revoke", response_model=ServiceKeyOut)
async def revoke_group_key(key_id: str, access: KeysAccess, db: DbSession) -> ServiceKeyOut:
    """Revoke one of this group's keys; another group's key is ``not_found``."""
    key = await revoke_service_key(
        db, owner=ServiceKeyOwner.group(access.group.id), key_id=key_id, revoked_by=access.user
    )
    return ServiceKeyOut.of(key)
