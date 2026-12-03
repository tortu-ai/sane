"""Publisher + analytics ORM models."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, timestamp_column


def _new_uuid() -> str:
    return str(uuid.uuid4())


class PublicationStatus(enum.StrEnum):
    """Outcome of a single publish attempt to one destination."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"  # e.g., stub adapter returned ok=False with known reason


class PublicationAttempt(Base):
    """A single publish attempt for a Post against one destination.

    Destinations are either a Connection (Tier 3 platform) or a
    RegisteredApp (Tier 1/2). Exactly one of ``connection_id`` or
    ``registered_app_id`` is populated per row.
    """

    __tablename__ = "publication_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    post_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    connection_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("connections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    registered_app_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("registered_apps.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    status: Mapped[PublicationStatus] = mapped_column(
        Enum(PublicationStatus, native_enum=False, length=16),
        nullable=False,
    )
    external_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    detail: Mapped[str] = mapped_column(String(1000), nullable=False, default="")

    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    created_at: Mapped[datetime] = timestamp_column()

    def __repr__(self) -> str:
        target = self.connection_id or self.registered_app_id
        return (
            f"<PublicationAttempt post={self.post_id!r} target={target!r} "
            f"status={self.status.value!r}>"
        )
