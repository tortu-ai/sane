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
from datetime import UTC, datetime

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.connections import crypto, tokens
from sane_core.connections.models import Connection, HealthStatus
from sane_core.connections.providers import run_test
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionTestResult,
    ConnectionUpdate,
    CredentialPayload,
)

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
# CRUD
# ---------------------------------------------------------------------------


async def list_connections(db: AsyncSession, *, owner: User) -> list[Connection]:
    """Return all connections owned by the given user, newest first."""
    stmt = (
        select(Connection)
        .where(Connection.owner_id == owner.id)
        .order_by(Connection.created_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_connection(db: AsyncSession, *, owner: User, connection_id: str) -> Connection | None:
    """Return the connection with this id IF it belongs to this user."""
    stmt = select(Connection).where(Connection.id == connection_id, Connection.owner_id == owner.id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_connection(
    db: AsyncSession, *, owner: User, payload: ConnectionCreate
) -> Connection:
    """Encrypt the credential payload and persist."""
    plaintext = _serialize_credentials(payload.credentials)
    ciphertext = crypto.encrypt(plaintext)

    connection = Connection(
        owner_id=owner.id,
        provider_type=payload.credentials.type,
        name=payload.name.strip(),
        scope=payload.scope.strip(),
        encrypted_credentials=ciphertext,
        health_status=HealthStatus.UNKNOWN,
    )
    db.add(connection)
    await db.flush()
    logger.info(
        "connection.created id=%s owner=%s type=%s",
        connection.id,
        owner.id,
        connection.provider_type.value,
    )
    return connection


async def update_connection(
    db: AsyncSession,
    *,
    owner: User,
    connection: Connection,
    payload: ConnectionUpdate,
) -> Connection:
    """Mutate an existing connection in place.

    Provider type is immutable; the discriminated union would refuse a
    credentials change that switches type, but we also guard at the service
    layer for defense in depth.
    """
    if payload.name is not None:
        connection.name = payload.name.strip()
    if payload.scope is not None:
        connection.scope = payload.scope.strip()
    if payload.credentials is not None:
        if payload.credentials.type != connection.provider_type:
            msg = "provider_type is immutable — create a new connection"
            raise ValueError(msg)
        plaintext = _serialize_credentials(payload.credentials)
        connection.encrypted_credentials = crypto.encrypt(plaintext)
        # Rotating a credential resets health to UNKNOWN and invalidates any
        # outstanding delegated tokens pointing at the old ciphertext.
        connection.health_status = HealthStatus.UNKNOWN
        await tokens.revoke_tokens_for_connection(db, connection_id=connection.id)
    await db.flush()
    logger.info(
        "connection.updated id=%s owner=%s type=%s",
        connection.id,
        owner.id,
        connection.provider_type.value,
    )
    return connection


async def delete_connection(db: AsyncSession, *, owner: User, connection: Connection) -> None:
    """Remove a connection. Idempotent from the router's perspective (caller checks existence first)."""
    logger.info(
        "connection.deleted id=%s owner=%s type=%s",
        connection.id,
        owner.id,
        connection.provider_type.value,
    )
    await db.delete(connection)
    await db.flush()


# ---------------------------------------------------------------------------
# Test / reveal (internal use — NEVER expose decrypted payload to clients)
# ---------------------------------------------------------------------------


async def test_connection(db: AsyncSession, *, connection: Connection) -> ConnectionTestResult:
    """Decrypt + dispatch to provider test + persist health result."""
    try:
        plaintext = crypto.decrypt(connection.encrypted_credentials)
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
    plaintext = crypto.decrypt(connection.encrypted_credentials)
    return _deserialize_credentials(plaintext)
