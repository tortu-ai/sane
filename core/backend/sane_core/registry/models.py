"""RegisteredApp ORM model."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.auth.models import User
from sane_core.database import Base, timestamp_column


def _new_uuid() -> str:
    return str(uuid.uuid4())


class AppStatus(enum.StrEnum):
    """Operational status of a registered app.

    Updated by the health poller (Phase 2 Commit 5). ``UNKNOWN`` is the
    initial state on registration; the first successful/failed health check
    transitions to ``HEALTHY`` or ``DEGRADED``.
    """

    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    OFFLINE = "offline"


class AppType(enum.StrEnum):
    """App category as advertised in the manifest's ``type`` field."""

    SANE_APP = "sane-app"  # Tier 1 — standalone Sane-based instance
    WORDPRESS = "wordpress"  # Tier 2 — WP site with the Sane connect plugin


class RegisteredApp(Base):
    """A Tier 1 or Tier 2 app registered with this Sane instance."""

    __tablename__ = "registered_apps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)

    # The user who registered this app owns the relationship. Only the owner
    # can remove or update it.
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # id from the remote manifest (e.g., "open-parcels"). Unique per Sane
    # instance so the same app can't be registered twice.
    manifest_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    base_url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False, index=True)

    app_type: Mapped[AppType] = mapped_column(
        Enum(AppType, native_enum=False, length=20),
        nullable=False,
    )

    # Full manifest JSON, stored as-is for the UI + capability introspection.
    # Includes capabilities, nav items, sane_api map, required_connections.
    manifest: Mapped[dict] = mapped_column(JSON, nullable=False)

    status: Mapped[AppStatus] = mapped_column(
        Enum(AppStatus, native_enum=False, length=16),
        nullable=False,
        default=AppStatus.UNKNOWN,
    )

    # Health poll audit
    last_health_ok: Mapped[bool | None] = mapped_column(nullable=True)
    last_health_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    owner: Mapped[User] = relationship("User", lazy="joined")

    def __repr__(self) -> str:
        return (
            f"<RegisteredApp id={self.id!r} manifest_id={self.manifest_id!r} "
            f"base_url={self.base_url!r} status={self.status.value!r}>"
        )
