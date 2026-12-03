# SPDX-License-Identifier: Apache-2.0
"""Which users and groups are demo data (``demo_marks``).

The seed marks every user and group it makes. The reset wipes exactly the
marked ones (plus groups only demo users belong to), so an operator's own
account on a demo site, or anything else in the database, is never touched.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, UUIDMixin, timestamp_column


class DemoMarkKind(StrEnum):
    """What a mark points at."""

    USER = "user"  # target_id is a users.id
    GROUP = "group"  # target_id is a tenants.id


class DemoMark(Base, UUIDMixin):
    """One user or group the demo seed made.

    ``target_id`` points at a different table for each kind, so it has no
    foreign key (like ``connections.owner_id``); the reset deletes a mark
    together with what it marks.
    """

    __tablename__ = "demo_marks"
    __table_args__ = (UniqueConstraint("kind", "target_id", name="uq_demo_marks_kind_target_id"),)

    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = timestamp_column()

    def __repr__(self) -> str:
        return f"<DemoMark {self.kind}:{self.target_id}>"
