# SPDX-License-Identifier: Apache-2.0
"""What the frontend needs to show the demo banner and the "try the demo" button."""

from __future__ import annotations

from datetime import UTC, datetime

from croniter import croniter
from pydantic import BaseModel, Field

from sane_core.config import Settings


class DemoInfo(BaseModel):
    """Present on ``GET /api/v1/auth/providers`` only when ``DEMO`` is on."""

    reset_every_minutes: int = Field(
        description="Minutes between demo resets (from DEMO_RESET_CRON), for the banner."
    )
    next_reset_at: datetime = Field(description="When the next demo reset is due (UTC).")


def demo_info(settings: Settings, *, now: datetime | None = None) -> DemoInfo | None:
    """The banner's facts, or None when demo mode is off.

    The gap is measured between the next two runs of ``DEMO_RESET_CRON``, so
    an uneven schedule reports the coming gap.
    """
    if not settings.demo:
        return None
    schedule = croniter(settings.demo_reset_cron, now or datetime.now(UTC))
    first: datetime = schedule.get_next(datetime)
    second: datetime = schedule.get_next(datetime)
    return DemoInfo(
        reset_every_minutes=round((second - first).total_seconds() / 60),
        next_reset_at=first,
    )
