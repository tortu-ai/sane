# SPDX-License-Identifier: Apache-2.0
"""Issuing, checking and revoking service keys.

Plain async service functions over an :class:`AsyncSession`; they flush but
never commit, so the caller owns the transaction.

A raw key looks like ``sane_<prefix>_<secret>``: ``prefix`` is 12 hex
characters stored in the clear to find the row, ``secret`` is 32 random bytes.
Only the SHA-256 of the whole key is stored. The key has 256 bits of
randomness, so a fast hash is enough (unlike a password).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access.registry import AccessClashError, get_access_registry
from sane_core.audit.service import record_audit
from sane_core.auth.models import User
from sane_core.errors import AuthzError, NotFoundError, SaneError, ValidationError
from sane_core.service_keys.models import ServiceKey, ServiceKeyOwnerKind
from sane_core.tenancy.models import Tenant

KEY_SCHEME = "sane"
_PREFIX_BYTES = 6  # 12 hex characters


class ServiceKeyInvalidError(SaneError):
    """No usable key: missing, malformed, unknown, revoked or expired.

    Every one of these gives the same answer, so a caller learns nothing
    about keys it doesn't hold.
    """

    slug = "service_key_invalid"
    status = 401

    def __init__(self) -> None:
        super().__init__(key="sane.error.service_key_invalid")


class ServiceKeyForbiddenError(AuthzError):
    """The key is valid but may not do this, or not in this group."""


@dataclass(frozen=True)
class ServiceKeyOwner:
    """Who a key acts for: the app (any group) or one group."""

    kind: ServiceKeyOwnerKind
    id: str

    @classmethod
    def app(cls, app_id: str) -> ServiceKeyOwner:
        return cls(ServiceKeyOwnerKind.APP, app_id)

    @classmethod
    def group(cls, tenant_id: str) -> ServiceKeyOwner:
        return cls(ServiceKeyOwnerKind.GROUP, tenant_id)


@dataclass(frozen=True)
class IssuedServiceKey:
    key: ServiceKey
    raw_key: str  # show this once; it is not stored


@dataclass(frozen=True)
class ServicePrincipal:
    """Who a request authenticated by service key is acting as."""

    key_id: str
    name: str
    owner_kind: ServiceKeyOwnerKind
    owner_id: str
    tenant_id: str | None  # the group this request works in, if any
    permissions: frozenset[str]


def hash_service_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _split(raw_key: str) -> tuple[str, str] | None:
    parts = raw_key.split("_", 2)
    if len(parts) != 3 or parts[0] != KEY_SCHEME or not parts[2]:
        return None
    prefix = parts[1]
    if len(prefix) != _PREFIX_BYTES * 2 or not all(c in "0123456789abcdef" for c in prefix):
        return None
    return prefix, parts[2]


def _check_permissions(permissions: Iterable[str]) -> list[str]:
    wanted = sorted(set(permissions))
    if not wanted:
        raise ValidationError(key="sane.error.service_key_permissions_required")
    registry = get_access_registry()
    unknown = [p for p in wanted if not registry.has_permission(p)]
    if unknown:
        raise AccessClashError(f"Permissions that aren't registered: {', '.join(unknown)}.")
    return wanted


async def issue_service_key(
    db: AsyncSession,
    *,
    owner: ServiceKeyOwner,
    name: str,
    permissions: Iterable[str],
    expires_at: datetime | None = None,
    created_by: User | None = None,
) -> IssuedServiceKey:
    """Make a key for *owner* with *permissions*; return it with the raw key.

    Every permission must be registered in :mod:`sane_core.access`
    (:class:`AccessClashError` otherwise). A group owner must exist.
    """
    cleaned_name = name.strip()
    if not cleaned_name:
        raise ValidationError(key="sane.error.service_key_name_required")
    granted = _check_permissions(permissions)
    if owner.kind is ServiceKeyOwnerKind.GROUP:
        if await db.get(Tenant, owner.id) is None:
            raise NotFoundError(key="sane.error.group_not_found")
    elif not owner.id.strip():
        raise ValidationError(key="sane.error.service_key_app_id_required")
    if expires_at is not None and expires_at.tzinfo is None:
        raise ValidationError(key="sane.error.service_key_expiry_naive")

    prefix = secrets.token_hex(_PREFIX_BYTES)
    raw_key = f"{KEY_SCHEME}_{prefix}_{secrets.token_urlsafe(32)}"
    key = ServiceKey(
        name=cleaned_name,
        owner_kind=owner.kind.value,
        owner_id=owner.id,
        prefix=prefix,
        key_hash=hash_service_key(raw_key),
        permissions=granted,
        expires_at=expires_at,
        created_by_id=created_by.id if created_by is not None else None,
    )
    db.add(key)
    await db.flush()
    await record_audit(
        db,
        action="service_key.issue",
        actor=created_by,
        tenant_id=owner.id if owner.kind is ServiceKeyOwnerKind.GROUP else None,
        target_kind="service_key",
        target_id=key.id,
        details={
            "owner": f"{owner.kind.value}:{owner.id}",
            "name": key.name,
            "prefix": prefix,
            "permissions": granted,
            "expires_at": expires_at.isoformat() if expires_at else None,
        },
    )
    return IssuedServiceKey(key=key, raw_key=raw_key)


async def list_service_keys(db: AsyncSession, *, owner: ServiceKeyOwner) -> list[ServiceKey]:
    """The owner's keys, revoked and expired ones included, newest first."""
    result = await db.execute(
        select(ServiceKey)
        .where(ServiceKey.owner_kind == owner.kind.value, ServiceKey.owner_id == owner.id)
        .order_by(ServiceKey.created_at.desc())
    )
    return list(result.scalars())


async def revoke_service_key(
    db: AsyncSession,
    *,
    owner: ServiceKeyOwner,
    key_id: str,
    revoked_by: User | None = None,
) -> ServiceKey:
    """Revoke one of *owner*'s keys. Revoking twice keeps the first time."""
    key = await db.get(ServiceKey, key_id)
    if key is None or (key.owner_kind, key.owner_id) != (owner.kind.value, owner.id):
        raise NotFoundError(key="sane.error.service_key_not_found")
    if key.revoked_at is None:
        key.revoked_at = datetime.now(UTC)
        await db.flush()
        await record_audit(
            db,
            action="service_key.revoke",
            actor=revoked_by,
            tenant_id=owner.id if owner.kind is ServiceKeyOwnerKind.GROUP else None,
            target_kind="service_key",
            target_id=key.id,
            details={"owner": f"{owner.kind.value}:{owner.id}", "prefix": key.prefix},
        )
    return key


async def authenticate_service_key(db: AsyncSession, raw_key: str) -> ServiceKey | None:
    """Return the usable key matching *raw_key*, or ``None``; records its use."""
    parts = _split(raw_key.strip())
    if parts is None:
        return None
    key = (
        await db.execute(select(ServiceKey).where(ServiceKey.prefix == parts[0]))
    ).scalar_one_or_none()
    if key is None or not hmac.compare_digest(key.key_hash, hash_service_key(raw_key.strip())):
        return None
    if not key.is_usable():
        return None
    if key.owner_kind == ServiceKeyOwnerKind.GROUP and await db.get(Tenant, key.owner_id) is None:
        return None
    key.last_used_at = datetime.now(UTC)
    await db.flush()
    return key


def check_service_permission(
    key: ServiceKey, *, permission: str, tenant_id: str | None
) -> ServicePrincipal:
    """The service-key form of :func:`sane_core.access.check_permission`.

    Raises :class:`AccessClashError` for an unregistered permission (a
    programming error, as for users) and :class:`ServiceKeyForbiddenError`
    when the key doesn't carry *permission*, or is a group's key and
    *tenant_id* names another group. Returns the principal to act as.
    """
    if not get_access_registry().has_permission(permission):
        raise AccessClashError(f"Permission {permission!r} isn't registered.")
    if permission not in key.permissions:
        raise ServiceKeyForbiddenError(
            key="sane.error.service_key_missing_permission", params={"permission": permission}
        )
    if key.owner_kind == ServiceKeyOwnerKind.GROUP:
        if tenant_id is not None and tenant_id != key.owner_id:
            raise ServiceKeyForbiddenError(key="sane.error.service_key_other_group")
        tenant_id = key.owner_id
    return ServicePrincipal(
        key_id=key.id,
        name=key.name,
        owner_kind=ServiceKeyOwnerKind(key.owner_kind),
        owner_id=key.owner_id,
        tenant_id=tenant_id,
        permissions=frozenset(key.permissions),
    )
