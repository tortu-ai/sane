# SPDX-License-Identifier: Apache-2.0
"""Service keys: API keys for Helm, app-to-app calls and devices.

A service key is a long random secret shown once when it is issued. Only its
SHA-256 hash is stored, with a short ``prefix`` (part of the key itself) so a
person can tell keys apart in a list and the server can find the row. A key
is owned by the app or by a group, carries a set of registered permissions
from :mod:`sane_core.access`, and can expire and be revoked.
"""

from __future__ import annotations

import enum
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, JSONDocument, TimestampMixin, UUIDMixin


class ServiceKeyOwnerKind(enum.StrEnum):
    """Who a service key acts for; ``owner_id`` holds that owner's id."""

    APP = "app"  # owner_id is the app's id ("helm", "bugout"); works in any group
    GROUP = "group"  # owner_id is a tenants.id; works only in that group


class ServiceKey(Base, UUIDMixin, TimestampMixin):
    """One API key. The raw key is never stored."""

    __tablename__ = "service_keys"
    __table_args__ = (
        CheckConstraint("owner_kind IN ('app', 'group')", name="owner_kind"),
        Index("ix_service_keys_owner_kind_owner_id", "owner_kind", "owner_id"),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    owner_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False)
    # The first part of the key after "sane_", shown in lists ("sane_3f9a1c2b7d4e...").
    prefix: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    # SHA-256 hex of the whole raw key.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # Registered permission keys this key may use (a sorted JSON list).
    permissions: Mapped[list[str]] = mapped_column(JSONDocument, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    def is_usable(self, *, now: datetime | None = None) -> bool:
        """Not revoked and not expired."""
        if self.revoked_at is not None:
            return False
        if self.expires_at is None:
            return True
        expires = self.expires_at
        if expires.tzinfo is None:  # set in Python without a zone: read as UTC
            expires = expires.replace(tzinfo=UTC)
        return (now or datetime.now(UTC)) < expires

    def __repr__(self) -> str:
        return (
            f"<ServiceKey id={self.id!r} prefix={self.prefix!r} "
            f"owner={self.owner_kind}:{self.owner_id}>"
        )
