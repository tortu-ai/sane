# SPDX-License-Identifier: Apache-2.0
"""Restart requests: an admin asked the app to restart from the admin screen.

The web process that takes the request stops itself; the job worker checks
this table every minute and stops itself when a request is newer than its
own start (:mod:`sane_core.admin.restart`). A supervisor, such as Docker's
``restart: unless-stopped``, starts both again.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, UUIDMixin


class RestartRequest(Base, UUIDMixin):
    """One time an admin asked the app to restart."""

    __tablename__ = "restart_requests"

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    requested_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
