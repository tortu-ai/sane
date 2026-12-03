# SPDX-License-Identifier: Apache-2.0
"""The audit log: one append-only row per thing that happened.

Rows are written with :func:`sane_core.audit.record_audit` and never changed
or deleted: the ORM refuses an update or delete of an :class:`AuditEvent`.
The ids in a row are plain strings, not foreign keys, so the history outlives
the users, groups and keys it mentions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Index, String, event
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, JSONDocument, UUIDMixin, timestamp_column


class AuditEvent(Base, UUIDMixin):
    """Who did what, acting as whom, in which group, to what, and when."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_tenant_id_occurred_at", "tenant_id", "occurred_at"),
        Index("ix_audit_events_actor_id_occurred_at", "actor_id", "occurred_at"),
        Index("ix_audit_events_target_kind_target_id", "target_kind", "target_id"),
    )

    occurred_at: Mapped[datetime] = timestamp_column()
    # Who did it: "user", "service_key" or "system", and that actor's id.
    actor_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Whom they acted as, when that differs (a key acts for its app or group;
    # an admin may act as another persona).
    acting_as_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    acting_as_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # The group it happened in, if any.
    tenant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    # What happened, as "<thing>.<verb>": "connection.create", "user.delete".
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_kind: Mapped[str | None] = mapped_column(String(50), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Small, secret-free context (see record_audit).
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<AuditEvent action={self.action!r} actor={self.actor_kind}:{self.actor_id} "
            f"target={self.target_kind}:{self.target_id}>"
        )


class AuditLogIsAppendOnlyError(RuntimeError):
    """An audit row was about to be changed or deleted."""


@event.listens_for(AuditEvent, "before_update")
def _refuse_update(_mapper: object, _connection: object, target: AuditEvent) -> None:
    msg = f"Audit events are append-only; {target!r} can't be changed."
    raise AuditLogIsAppendOnlyError(msg)


@event.listens_for(AuditEvent, "before_delete")
def _refuse_delete(_mapper: object, _connection: object, target: AuditEvent) -> None:
    msg = f"Audit events are append-only; {target!r} can't be deleted."
    raise AuditLogIsAppendOnlyError(msg)
