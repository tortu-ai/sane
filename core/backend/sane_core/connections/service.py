"""Connections Hub business logic — encrypt, CRUD, test.

Security contracts enforced here:
- Credentials are never stored in plaintext.
- Credentials are never returned in API responses (service layer never hands
  them back to the router).
- Credentials are decrypted only inside service-layer operations that need
  them (the ``test`` endpoint, and — in Phase 2 Commit 2 — delegated tokens).
- The service logs operation types but never logs credential bytes.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.service import record_audit
from sane_core.auth.models import User
from sane_core.connections import crypto, tokens
from sane_core.connections.models import Connection, HealthStatus, OwnerKind
from sane_core.connections.providers import run_test
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionTestResult,
    ConnectionUpdate,
    CredentialPayload,
)
from sane_core.tenancy.models import Tenant

if TYPE_CHECKING:
    from sane_core.service_keys.service import ServicePrincipal


logger = logging.getLogger(__name__)

# Runtime-safe adapter for the discriminated union — Pydantic v2 pattern for
# validating raw JSON into the right credential variant.
_credential_adapter: TypeAdapter[CredentialPayload] = TypeAdapter(CredentialPayload)


# ---------------------------------------------------------------------------
# Credential serialization
# ---------------------------------------------------------------------------


def _serialize_credentials(payload: CredentialPayload) -> str:
    """Turn a validated Pydantic payload into JSON for encryption."""
    return payload.model_dump_json()


def _deserialize_credentials(plaintext: str) -> dict:
    """Decode a decrypted JSON document back to a dict (provider-type aware)."""
    return json.loads(plaintext)


# ---------------------------------------------------------------------------
# Owners
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConnectionOwner:
    """Who a connection belongs to: a user, a group or the app.

    Every service function that takes ``owner`` accepts either one of these
    or a :class:`~sane_core.auth.models.User` (shorthand for that user).
    """

    kind: OwnerKind
    id: str

    @classmethod
    def user(cls, user_id: str) -> ConnectionOwner:
        return cls(OwnerKind.USER, user_id)

    @classmethod
    def group(cls, tenant_id: str) -> ConnectionOwner:
        return cls(OwnerKind.GROUP, tenant_id)

    @classmethod
    def app(cls, app_id: str) -> ConnectionOwner:
        return cls(OwnerKind.APP, app_id)

    def __str__(self) -> str:
        return f"{self.kind.value}:{self.id}"


def _as_owner(owner: User | ConnectionOwner) -> ConnectionOwner:
    return owner if isinstance(owner, ConnectionOwner) else ConnectionOwner.user(owner.id)


def _owned_by(owner: ConnectionOwner):
    return (Connection.owner_kind == owner.kind.value) & (Connection.owner_id == owner.id)


class UnknownOwnerError(ValueError):
    """The user or group a connection would belong to doesn't exist."""


async def _check_owner_exists(db: AsyncSession, owner: ConnectionOwner) -> None:
    if owner.kind is OwnerKind.APP:
        if not owner.id.strip():
            msg = "An app-owned connection needs the app's id."
            raise UnknownOwnerError(msg)
        return
    model = User if owner.kind is OwnerKind.USER else Tenant
    if await db.get(model, owner.id) is None:
        msg = f"No {owner.kind.value} with id {owner.id!r}."
        raise UnknownOwnerError(msg)


async def _audit(
    db: AsyncSession,
    action: str,
    *,
    owner: User | ConnectionOwner,
    actor: User | ServicePrincipal | None,
    connection: Connection,
    details: dict | None = None,
) -> None:
    """Record a connection change. The actor defaults to a user owner."""
    resolved = _as_owner(owner)
    if actor is None and isinstance(owner, User):
        actor = owner
    await record_audit(
        db,
        action=action,
        actor=actor,
        tenant_id=resolved.id if resolved.kind is OwnerKind.GROUP else None,
        target_kind="connection",
        target_id=connection.id,
        details={
            "owner": str(resolved),
            "provider_type": connection.provider_type.value,
            **(details or {}),
        },
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


async def list_connections(db: AsyncSession, *, owner: User | ConnectionOwner) -> list[Connection]:
    """Return all connections of the given owner (a user, group or the app), newest first."""
    stmt = (
        select(Connection).where(_owned_by(_as_owner(owner))).order_by(Connection.created_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_connection(
    db: AsyncSession, *, owner: User | ConnectionOwner, connection_id: str
) -> Connection | None:
    """Return the connection with this id IF it belongs to this owner."""
    stmt = select(Connection).where(Connection.id == connection_id, _owned_by(_as_owner(owner)))
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_connection(
    db: AsyncSession,
    *,
    owner: User | ConnectionOwner,
    payload: ConnectionCreate,
    actor: User | ServicePrincipal | None = None,
) -> Connection:
    """Encrypt the credential payload and persist it for *owner*.

    A :class:`ConnectionOwner` for a user or group must name one that
    exists (:class:`UnknownOwnerError` otherwise). Records a
    ``connection.create`` audit event by *actor* (default: a user owner).
    """
    resolved = _as_owner(owner)
    if isinstance(owner, ConnectionOwner):
        await _check_owner_exists(db, resolved)
    plaintext = _serialize_credentials(payload.credentials)
    ciphertext, key_version = crypto.encrypt_versioned(plaintext)

    connection = Connection(
        owner_kind=resolved.kind.value,
        owner_id=resolved.id,
        provider_type=payload.credentials.type,
        name=payload.name.strip(),
        scope=payload.scope.strip(),
        encrypted_credentials=ciphertext,
        key_version=key_version,
        health_status=HealthStatus.UNKNOWN,
    )
    db.add(connection)
    await db.flush()
    logger.info(
        "connection.created id=%s owner=%s type=%s",
        connection.id,
        resolved,
        connection.provider_type.value,
    )
    await _audit(
        db,
        "connection.create",
        owner=owner,
        actor=actor,
        connection=connection,
        details={"name": connection.name},
    )
    return connection


async def update_connection(
    db: AsyncSession,
    *,
    owner: User | ConnectionOwner,
    connection: Connection,
    payload: ConnectionUpdate,
    actor: User | ServicePrincipal | None = None,
) -> Connection:
    """Mutate an existing connection in place; records ``connection.update``.

    Provider type is immutable; the discriminated union would refuse a
    credentials change that switches type, but we also guard at the service
    layer for defense in depth.
    """
    fields = [
        name for name in ("name", "scope", "credentials") if getattr(payload, name) is not None
    ]
    if payload.name is not None:
        connection.name = payload.name.strip()
    if payload.scope is not None:
        connection.scope = payload.scope.strip()
    if payload.credentials is not None:
        if payload.credentials.type != connection.provider_type:
            msg = "provider_type is immutable — create a new connection"
            raise ValueError(msg)
        plaintext = _serialize_credentials(payload.credentials)
        connection.encrypted_credentials, connection.key_version = crypto.encrypt_versioned(
            plaintext
        )
        # Rotating a credential resets health to UNKNOWN and invalidates any
        # outstanding delegated tokens pointing at the old ciphertext.
        connection.health_status = HealthStatus.UNKNOWN
        await tokens.revoke_tokens_for_connection(db, connection_id=connection.id)
    await db.flush()
    logger.info(
        "connection.updated id=%s owner=%s type=%s",
        connection.id,
        _as_owner(owner),
        connection.provider_type.value,
    )
    await _audit(
        db,
        "connection.update",
        owner=owner,
        actor=actor,
        connection=connection,
        details={"fields": fields},
    )
    return connection


async def delete_connection(
    db: AsyncSession,
    *,
    owner: User | ConnectionOwner,
    connection: Connection,
    actor: User | ServicePrincipal | None = None,
) -> None:
    """Remove a connection; records ``connection.delete``.

    Idempotent from the router's perspective (caller checks existence first).
    """
    logger.info(
        "connection.deleted id=%s owner=%s type=%s",
        connection.id,
        _as_owner(owner),
        connection.provider_type.value,
    )
    await _audit(
        db,
        "connection.delete",
        owner=owner,
        actor=actor,
        connection=connection,
        details={"name": connection.name},
    )
    await db.delete(connection)
    await db.flush()
    from sane_core.connections.google import forget_access_token  # noqa: PLC0415 — cycle

    forget_access_token(connection.id)


# ---------------------------------------------------------------------------
# Test / reveal (internal use — NEVER expose decrypted payload to clients)
# ---------------------------------------------------------------------------


async def test_connection(db: AsyncSession, *, connection: Connection) -> ConnectionTestResult:
    """Decrypt + dispatch to provider test + persist health result."""
    try:
        plaintext = crypto.decrypt(connection.encrypted_credentials, connection.key_version)
        credentials = _deserialize_credentials(plaintext)
    except Exception as exc:
        logger.warning("connection.test_failed id=%s reason=%s", connection.id, type(exc).__name__)
        connection.health_status = HealthStatus.FAILED
        await db.flush()
        return ConnectionTestResult(
            ok=False,
            detail="Failed to decrypt stored credentials.",
            checked_at=datetime.now(UTC),
        )

    result = await run_test(connection.provider_type, credentials)
    connection.health_status = HealthStatus.OK if result.ok else HealthStatus.FAILED
    connection.last_used_at = datetime.now(UTC)
    await db.flush()
    logger.info("connection.tested id=%s ok=%s", connection.id, result.ok)
    return result


async def reveal_credentials_for_delegation(connection: Connection) -> dict:
    """Decrypt and return the credential payload for internal delegated-token issuance.

    This function is the ONLY non-test path through which plaintext credentials
    leave the database. Callers are responsible for (a) checking scope and
    (b) never returning the payload to external clients without delegation tokens.

    Phase 2 Commit 2 wires the delegated-token router to this helper.
    """
    plaintext = crypto.decrypt(connection.encrypted_credentials, connection.key_version)
    return _deserialize_credentials(plaintext)


# ---------------------------------------------------------------------------
# Key rotation
# ---------------------------------------------------------------------------


@dataclass
class RotationResult:
    """What :func:`rotate_connection_keys` did."""

    current_version: int
    rotated: int = 0
    failed: list[str] = field(default_factory=list)  # connection ids it couldn't decrypt


async def rotate_connection_keys(db: AsyncSession, *, batch_size: int = 200) -> RotationResult:
    """Re-encrypt every secret not under the current key with the current key.

    Run after adding a new key version to CONNECTIONS_KEYS. The secret itself
    doesn't change, so delegated tokens stay valid. A row whose key version
    is no longer configured, or that won't decrypt, is left as it is and
    listed in ``failed``. Flushes after each batch; the caller commits.
    """
    result = RotationResult(current_version=crypto.current_key_version())
    last_id = ""
    while True:
        batch = list(
            (
                await db.execute(
                    select(Connection)
                    .where(
                        Connection.key_version != result.current_version,
                        Connection.id > last_id,
                    )
                    .order_by(Connection.id)
                    .limit(batch_size)
                )
            ).scalars()
        )
        if not batch:
            await record_audit(
                db,
                action="connections.rotate_keys",
                details={
                    "key_version": result.current_version,
                    "rotated": result.rotated,
                    "failed": len(result.failed),
                },
            )
            return result
        for connection in batch:
            try:
                connection.encrypted_credentials, connection.key_version = crypto.reencrypt(
                    connection.encrypted_credentials, connection.key_version
                )
            except crypto.CredentialTamperError:
                result.failed.append(connection.id)
                logger.warning("connection.rotate_failed id=%s", connection.id)
            else:
                result.rotated += 1
        last_id = batch[-1].id
        await db.flush()
