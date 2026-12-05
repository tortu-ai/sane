# SPDX-License-Identifier: Apache-2.0
"""Restarting the app from the admin screen.

A plugin switched off in settings stops answering at once, but its code
stays loaded until the process restarts (:mod:`sane_core.plugins.switches`).
This gives the screens a Restart button:

| Route | Does |
|---|---|
| ``GET /admin/restart`` | whether restarting from the screen is on here, and when this process started |
| ``POST /admin/restart`` | record the request, answer 202, then stop this web process |

Both need a Sane super admin with two-step sign-in. It is off unless
``APP_RESTART_ENABLED`` is true, because it only works where a supervisor
starts the app again: Docker's ``restart: unless-stopped`` (Sane's compose
files) or systemd. Without one, the button would just stop the site.

How it restarts: the web process sends itself ``SIGTERM`` a moment after
answering, so uvicorn finishes the requests in flight and exits; Docker
starts the container again. The job worker runs ``sane:restart_check`` every
minute and does the same when it finds a request newer than its own start.
Run uvicorn with one worker per container (Sane's default): with
``--workers`` above one, only the worker that took the request restarts.

The screens poll ``GET /api/v1/health`` (or ``GET /admin/restart`` for a
newer ``started_at``) to see the app come back.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from procrastinate import Blueprint
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access.deps import SaneAdmin
from sane_core.admin.models import RestartRequest
from sane_core.audit.service import record_audit
from sane_core.config import get_settings
from sane_core.deps import DbSession

logger = logging.getLogger(__name__)

router = APIRouter()

#: When this process started (imported at boot, so close enough).
PROCESS_STARTED_AT = datetime.now(UTC)

#: Seconds between the 202 answer and the web process stopping itself.
STOP_DELAY_SECONDS = 1.0

#: The worker's check, inside core's ``sane`` job namespace.
RESTART_CHECK_TASK = "restart_check"


class RestartStatus(BaseModel):
    """``GET /admin/restart``: whether the button works here."""

    enabled: bool
    started_at: datetime


class RestartAccepted(BaseModel):
    """``POST /admin/restart``: the request was recorded; the app is stopping."""

    restarting: bool = True
    requested_at: datetime


def _stop_this_process() -> None:
    logger.warning("app.restarting pid=%d", os.getpid())
    os.kill(os.getpid(), signal.SIGTERM)


def schedule_stop(delay: float = STOP_DELAY_SECONDS) -> None:
    """Stop this process ``delay`` seconds from now (after the answer is sent)."""
    asyncio.get_running_loop().call_later(delay, _stop_this_process)


async def latest_request_at(db: AsyncSession) -> datetime | None:
    """When the newest restart request was made, or None."""
    return (await db.execute(select(func.max(RestartRequest.requested_at)))).scalar_one_or_none()


async def restart_due(db: AsyncSession, *, started_at: datetime = PROCESS_STARTED_AT) -> bool:
    """Whether an admin asked for a restart after this process started."""
    latest = await latest_request_at(db)
    return latest is not None and latest > started_at


@router.get("", response_model=RestartStatus, summary="Whether the app can restart from here")
async def restart_status(_admin: SaneAdmin) -> RestartStatus:
    return RestartStatus(enabled=get_settings().app_restart_enabled, started_at=PROCESS_STARTED_AT)


@router.post(
    "",
    response_model=RestartAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Restart the app",
)
async def request_restart(admin: SaneAdmin, db: DbSession) -> RestartAccepted:
    if not get_settings().app_restart_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "restart_off: restarting from the screen is off here "
                "(APP_RESTART_ENABLED); restart the app on its server"
            ),
        )
    row = RestartRequest(requested_by_id=admin.id, requested_at=datetime.now(UTC))
    db.add(row)
    await record_audit(db, action="app.restart_requested", actor=admin, target_kind="app")
    await db.flush()
    # The request's session commits before the answer goes out (sane_core.deps),
    # so the worker sees the row; this process stops a moment later.
    schedule_stop()
    return RestartAccepted(requested_at=row.requested_at)


def add_restart_task(blueprint: Blueprint) -> Blueprint:
    """Add the worker's once-a-minute restart check to core's ``blueprint``.

    :func:`sane_core.jobs.app.core_blueprints` calls this only with
    ``APP_RESTART_ENABLED`` on.
    """

    @blueprint.periodic(cron="* * * * *")
    @blueprint.task(name=RESTART_CHECK_TASK, queueing_lock=f"sane:{RESTART_CHECK_TASK}")
    async def restart_check(timestamp: int) -> None:
        from sane_core.database import get_sessionmaker  # noqa: PLC0415

        async with get_sessionmaker()() as db:
            due = await restart_due(db)
        if due:
            logger.warning("jobs.worker_restarting timestamp=%d", timestamp)
            schedule_stop(0.1)

    return blueprint
