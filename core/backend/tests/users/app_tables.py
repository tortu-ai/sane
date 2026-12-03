"""Stand-in app tables for the export and "delete my data" tests."""

from __future__ import annotations

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, SoftDeleteMixin, TimestampMixin, UUIDMixin


class Landmark(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    """An app table keyed on its user that follows the soft-delete rule."""

    __tablename__ = "testapp_landmarks"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Looks like a secret: the export's backstop must drop it.
    share_token: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Ping(Base, UUIDMixin):
    """An app table without soft delete, whose rows are removed outright."""

    __tablename__ = "testapp_pings"

    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    note: Mapped[str] = mapped_column(String(100), nullable=False)
