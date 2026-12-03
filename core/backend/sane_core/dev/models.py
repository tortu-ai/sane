"""Developer Tools ORM models — SaneConfig singleton + DevAuditLog.

See ADR-0008. SaneConfig is enforced as a single-row table (CHECK id=1). The
audit log is append-only; row counts are what drive the size-threshold alert
surfaced in the Settings UI.
"""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.auth.models import User
from sane_core.database import Base, timestamp_column


def _new_uuid() -> str:
    return str(uuid.uuid4())


class SaneConfig(Base):
    """Single-row instance configuration. See ADR-0008 §1."""

    __tablename__ = "sane_config"
    # Singleton: only one row ever, pk=1.
    __table_args__ = (CheckConstraint("id = 1", name="sane_config_singleton"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)

    developer_tools_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.false()
    )
    developer_tools_enabled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    developer_tools_enabled_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    enabled_by: Mapped[User | None] = relationship("User", lazy="selectin")

    def __repr__(self) -> str:
        return f"<SaneConfig developer_tools_enabled={self.developer_tools_enabled}>"


class DevAuditLog(Base):
    """Append-only audit trail for every /api/v1/dev/* call. See ADR-0008 §4.

    ``request_params`` holds a safe subset — never raw tokens, never passwords.
    """

    __tablename__ = "dev_audit_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    created_at: Mapped[datetime] = timestamp_column()

    actor_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    route: Mapped[str] = mapped_column(String(255), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    request_params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    target_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    actor: Mapped[User] = relationship("User", foreign_keys=[actor_user_id], lazy="selectin")
    target: Mapped[User | None] = relationship(
        "User", foreign_keys=[target_user_id], lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<DevAuditLog route={self.route!r} status={self.status_code}>"
