# SPDX-License-Identifier: Apache-2.0
"""The feed refresh timer: a periodic task for Sane's job worker.

When ``MAPS_FEED_REFRESH_CRON`` is set (a cron expression, for example
``*/5 * * * *``; add a sixth field for seconds), the worker runs
``maps:refresh_feeds`` on that schedule, which fetches every registered
layer's feed. Unset (the default), no task is registered and feeds are only
fetched when a read finds them missing or stale.

The feed cache lives in process memory, so the timer keeps the *worker
process's* copy warm. The web process's reads still fetch on their own until
the cache is shared (see the README).
"""

from __future__ import annotations

import logging

from sane_core.jobs import Blueprint

from sane_plugin_maps.cache import refresh
from sane_plugin_maps.config import get_maps_settings
from sane_plugin_maps.layers import list_layers

logger = logging.getLogger(__name__)


async def refresh_all_feeds() -> int:
    """Fetch every registered layer's feed now. Returns how many layers there were.

    A failed fetch is recorded on that layer's cache entry (and logged), not
    raised, so one bad feed never stops the rest.
    """
    layers = list_layers()
    for layer in layers:
        await refresh(layer, force=True)
    return len(layers)


def build_job_blueprint() -> Blueprint | None:
    """The plugin's job blueprint, or None when ``MAPS_FEED_REFRESH_CRON`` is unset."""
    cron = get_maps_settings().feed_refresh_cron.strip()
    if not cron:
        return None
    blueprint = Blueprint()

    @blueprint.periodic(cron=cron)
    @blueprint.task(name="refresh_feeds", queueing_lock="maps:refresh_feeds")
    async def refresh_feeds(timestamp: int) -> None:
        count = await refresh_all_feeds()
        logger.info("maps.feeds_refreshed layers=%d timestamp=%d", count, timestamp)

    # Parse the schedule now, so a bad MAPS_FEED_REFRESH_CRON stops the worker
    # at startup instead of failing quietly on every tick.
    for periodic_task in blueprint.periodic_registry.periodic_tasks.values():
        try:
            _ = periodic_task.croniter  # a cached property: parsing happens here
        except ValueError as exc:
            msg = f"MAPS_FEED_REFRESH_CRON is not a valid cron expression: {exc}"
            raise ValueError(msg) from exc
    return blueprint
