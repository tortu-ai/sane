"""Delegated token model + service.

A DelegatedToken is a short-lived credential Sane issues to a registered
Tier 1 app so it can act on behalf of a Connection WITHOUT holding the
underlying credential. Issuance flow:

1. Satellite app (identified by requesting_app_id — a RegisteredApp, or
   None in Phase 2 before the Registry lands) calls
   POST /api/v1/connections/{id}/delegate.
2. Sane validates the Connection belongs to the authenticated user and
   that the scope permits this requesting_app.
3. Sane generates a fresh token (secrets.token_hex(32)), stores SHA-256
   of the token, and returns (raw_token, expires_at). The decrypted
   credentials are never returned over HTTP.
4. Token can be revoked at any time by deleting the row. Removing a
   registered app revokes every token issued to it.

Not built yet: authenticating the calling app itself, and the proxy that
would let an app use a token to reach the third-party service. Until then a
token grants nothing on its own.

Tokens are SINGLE-USE in the audit sense: every resolution stamps used_at
so SEC reviews can spot unexpected usage patterns. They are NOT single-use
at the enforcement layer — a satellite can keep using the same token
until it expires. Enforcement happens at expires_at.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, ForeignKey, String, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.connections.models import Connection
from sane_core.database import Base, timestamp_column

logger = logging.getLogger(__name__)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class DelegatedToken(Base):
    """Short-lived token that authorizes a requesting app to use a Connection."""

    __tablename__ = "delegated_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)

    connection_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Nullable until the Registry ships in Phase 2 Commit 4. Once RegisteredApp
    # exists, non-null values are FKs into that table.
    requesting_app_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Audit fields
    created_at: Mapped[datetime] = timestamp_column()
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    connection: Mapped[Connection] = relationship("Connection", lazy="joined")

    def is_expired(self, *, now: datetime | None = None) -> bool:
        reference = now or datetime.now(UTC)
        expires = self.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        return reference >= expires

    def __repr__(self) -> str:
        return (
            f"<DelegatedToken id={self.id!r} connection={self.connection_id!r} "
            f"app={self.requesting_app_id!r} expired={self.is_expired()}>"
        )


# ---------------------------------------------------------------------------
# Token generation + hashing (same pattern as session tokens in sane_core.auth.service)
# ---------------------------------------------------------------------------


def generate_token() -> str:
    """Return a fresh 64-hex-character raw delegated token."""
    return secrets.token_hex(32)


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a raw delegated token (DB-safe form)."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Service-layer helpers
# ---------------------------------------------------------------------------


def _scope_allows_app(scope: str, requesting_app_id: str | None) -> bool:
    """Return True if the connection's scope permits this requesting app.

    Scope syntax (simple for Phase 2):
        "*"                           — unrestricted (any app may delegate)
        "app-1,app-2"                 — allowlist of RegisteredApp ids
        ""                             — no app is allowed (delegation disabled)

    An empty requesting_app_id (None) is treated as "local caller" and is
    allowed iff scope is "*". This guards against an accidental local issue
    that would otherwise bypass the scope check.
    """
    scope = scope.strip()
    if scope == "*":
        return True
    if not scope:
        return False
    if requesting_app_id is None:
        return False
    allowlist = {s.strip() for s in scope.split(",") if s.strip()}
    return requesting_app_id in allowlist


async def create_delegated_token(
    db: AsyncSession,
    *,
    connection: Connection,
    requesting_app_id: str | None,
    expire_hours: int = 1,
) -> tuple[DelegatedToken, str]:
    """Issue a new delegated token. Returns (row, raw_token).

    Raises :class:`PermissionError` if the connection scope does not
    permit this requesting_app_id.
    """
    if not _scope_allows_app(connection.scope, requesting_app_id):
        msg = (
            "Scope does not permit delegation to this requesting app. "
            "Update the connection scope to include this app id."
        )
        raise PermissionError(msg)

    raw = generate_token()
    token = DelegatedToken(
        connection_id=connection.id,
        requesting_app_id=requesting_app_id,
        token_hash=hash_token(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=expire_hours),
    )
    db.add(token)
    await db.flush()
    logger.info(
        "delegated_token.issued id=%s connection=%s app=%s expires_at=%s",
        token.id,
        connection.id,
        requesting_app_id,
        token.expires_at.isoformat(),
    )
    return token, raw


async def resolve_token(db: AsyncSession, raw_token: str) -> DelegatedToken | None:
    """Return the token matching the raw value IFF non-expired.

    Stamps used_at on successful resolution. Returns None for unknown or
    expired tokens — callers treat both as auth failures.
    """
    token_hash = hash_token(raw_token)
    stmt = select(DelegatedToken).where(DelegatedToken.token_hash == token_hash)
    result = await db.execute(stmt)
    token = result.scalar_one_or_none()
    if token is None or token.is_expired():
        return None
    token.used_at = datetime.now(UTC)
    await db.flush()
    logger.info(
        "delegated_token.resolved id=%s connection=%s app=%s",
        token.id,
        token.connection_id,
        token.requesting_app_id,
    )
    return token


async def revoke_tokens_for_connection(db: AsyncSession, *, connection_id: str) -> int:
    """Delete all delegated tokens issued against a connection. Return count removed.

    Called when a Connection is updated (rotate credentials) or removed — any
    outstanding delegated tokens become invalid alongside.
    """
    stmt = select(DelegatedToken).where(DelegatedToken.connection_id == connection_id)
    result = await db.execute(stmt)
    tokens = result.scalars().all()
    for t in tokens:
        await db.delete(t)
    await db.flush()
    if tokens:
        logger.info(
            "delegated_token.revoked_bulk connection=%s count=%d",
            connection_id,
            len(tokens),
        )
    return len(tokens)


async def revoke_tokens_for_app(db: AsyncSession, *, app_id: str) -> int:
    """Delete all delegated tokens issued to a registered app. Return count removed."""
    stmt = select(DelegatedToken).where(DelegatedToken.requesting_app_id == app_id)
    result = await db.execute(stmt)
    rows = result.scalars().all()
    for t in rows:
        await db.delete(t)
    await db.flush()
    if rows:
        logger.info("delegated_token.revoked_for_app app=%s count=%d", app_id, len(rows))
    return len(rows)
