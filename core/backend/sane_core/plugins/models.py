# SPDX-License-Identifier: Apache-2.0
"""Plugin switches: which installed plugins an admin has turned off.

One row per plugin an admin has switched on or off in settings. No row means
the plugin is on (installed and pinned is still what makes it available; the
switch only turns an available plugin off and back on). Switching a plugin
off keeps its data: nothing here touches the plugin's own tables.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base


class PluginSwitch(Base):
    """Whether one plugin is on, and who last switched it."""

    __tablename__ = "plugin_switches"

    # The plugin's id, as its manifest gives it (``costs``, ``maps``).
    plugin_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    changed_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<PluginSwitch {self.plugin_id} enabled={self.enabled}>"
