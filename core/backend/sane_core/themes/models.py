"""Theme ORM model."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.auth.models import User
from sane_core.database import Base, timestamp_column


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Theme(Base):
    """A named theme owned by an operator.

    Tokens is a JSON object mapping CSS custom property names (e.g.
    ``--primary``) to their values. The frontend injects them at mount so
    switching themes requires no rebuild.
    """

    __tablename__ = "themes"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_themes_owner_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")

    tokens: Mapped[dict] = mapped_column(JSON, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    owner: Mapped[User] = relationship("User", lazy="joined")

    def __repr__(self) -> str:
        return f"<Theme id={self.id!r} name={self.name!r} active={self.is_active}>"
