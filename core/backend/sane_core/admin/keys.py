# SPDX-License-Identifier: Apache-2.0
"""Issuing service keys over HTTP: shared checks for the app and group routes."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access.registry import AccessClashError
from sane_core.admin.schemas import ServiceKeyCreate, ServiceKeyIssued, ServiceKeyOut, as_utc
from sane_core.auth.models import User
from sane_core.errors import ValidationError
from sane_core.service_keys import ServiceKeyOwner, issue_service_key


async def issue_key_over_http(
    db: AsyncSession, *, owner: ServiceKeyOwner, body: ServiceKeyCreate, issued_by: User
) -> ServiceKeyIssued:
    """Issue a key through :func:`issue_service_key` (which audits it).

    An expiry must be in the future; an unregistered permission is a 422.
    """
    expires_at = as_utc(body.expires_at)
    if expires_at is not None and expires_at <= datetime.now(UTC):
        raise ValidationError("A key's expiry must be in the future.")
    try:
        issued = await issue_service_key(
            db,
            owner=owner,
            name=body.name,
            permissions=body.permissions,
            expires_at=expires_at,
            created_by=issued_by,
        )
    except AccessClashError as exc:
        raise ValidationError(str(exc)) from exc
    out = ServiceKeyOut.of(issued.key)
    return ServiceKeyIssued(**out.model_dump(), key=issued.raw_key)
