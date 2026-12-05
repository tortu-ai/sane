# SPDX-License-Identifier: Apache-2.0
"""The plugin switch table: which plugins an admin switched off in settings.

One row per plugin someone has switched; a plugin with no row is on. The
table is install-wide (not per group): a switched-off plugin is off for
everyone. Rows are never deleted when a plugin is switched back on, so the
last change and who made it stay visible.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, timestamp_column


class PluginSwitch(Base):
    """Whether one plugin is switched on, and the last change to it."""

    __tablename__ = "plugin_switches"

    #: The plugin's id (its entry-point name), e.g. ``costs``.
    plugin_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    is_on: Mapped[bool] = mapped_column(Boolean, nullable=False)
    changed_at: Mapped[datetime] = timestamp_column()
    changed_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    def __repr__(self) -> str:
        return f"<PluginSwitch {self.plugin_id!r} on={self.is_on}>"
