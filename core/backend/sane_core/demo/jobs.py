# SPDX-License-Identifier: Apache-2.0
"""The demo reset as a periodic job on Sane's job worker (``sane_core.jobs``).

With ``DEMO`` on, the worker runs ``sane:demo_reset`` on ``DEMO_RESET_CRON``
(default every 6 hours): it wipes the demo data and seeds it again. Off, no
task is registered. The reset itself still refuses without ``DEMO`` and, with
``ENV=production``, without ``DEMO_ALLOW_PRODUCTION_RESET`` (see
:func:`sane_core.demo.service.check_demo_reset_allowed`); a refused run fails
the job, so it shows in the worker's log and the job table.
"""

from __future__ import annotations

import logging

from procrastinate import Blueprint

from sane_core.config import Settings, get_settings
from sane_core.database import get_sessionmaker
from sane_core.demo.service import DemoSeedResult, reset_demo

logger = logging.getLogger(__name__)

#: The task's name inside core's ``sane`` job namespace.
DEMO_RESET_TASK = "demo_reset"


async def run_demo_reset(settings: Settings | None = None) -> DemoSeedResult:
    """Wipe and reseed the demo data in a transaction of its own, then commit."""
    async with get_sessionmaker()() as db:
        result = await reset_demo(db, settings=settings)
        await db.commit()
    return result


def build_demo_blueprint(settings: Settings | None = None) -> Blueprint | None:
    """A fresh blueprint holding the demo reset, or None when ``DEMO`` is off."""
    settings = settings or get_settings()
    if not settings.demo:
        return None
    blueprint = Blueprint()

    @blueprint.periodic(cron=settings.demo_reset_cron)
    @blueprint.task(name=DEMO_RESET_TASK, queueing_lock=f"sane:{DEMO_RESET_TASK}")
    async def demo_reset(timestamp: int) -> None:
        result = await run_demo_reset()
        logger.info(
            "demo.reset_done users=%d posts=%d timestamp=%d",
            result.users,
            result.posts,
            timestamp,
        )

    return blueprint
