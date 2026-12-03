# SPDX-License-Identifier: Apache-2.0
"""Feed cache: each layer's feed is fetched at most once per interval.

All fetching goes through one coroutine, :func:`refresh`. Reads
(:func:`get_layer_data`) call it too, so data is fetched lazily on first use
and again once it is stale. Sane has no job scheduler yet; when it gets one,
a job can call ``refresh(layer)`` on a timer to keep feeds warm and the read
path stays the same.

The cache lives in process memory: each worker process keeps its own copy,
and a restart starts empty. If a fetch fails and older data is cached, the
older data keeps being served (with the error recorded) until a later fetch
succeeds.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sane_plugin_maps.config import get_maps_settings
from sane_plugin_maps.errors import FeedError, LayerNotFoundError
from sane_plugin_maps.feeds import FeedFetcher
from sane_plugin_maps.layers import LayerDefinition, get_layer

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """What the cache holds for one layer."""

    data: dict[str, Any] | None = None
    fetched_at: datetime | None = None  # last successful fetch (UTC)
    error: str | None = None  # message from the last failed fetch, if it failed
    attempted_at: float | None = None  # monotonic time of the last attempt
    attempt_failed: bool = False
    # Parsed geometries for the checks, built on first use per fetch.
    index: Any = field(default=None, repr=False)


class FeedCache:
    """Per-layer cache of fetched feeds.

    ``fetcher_factory`` builds the :class:`FeedFetcher` for each fetch (tests
    pass one with a mock transport); ``clock`` is a monotonic clock.
    """

    def __init__(
        self,
        *,
        fetcher_factory: Callable[[], FeedFetcher] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.fetcher_factory = fetcher_factory or FeedFetcher
        self.clock = clock
        self._entries: dict[str, CacheEntry] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def entry(self, layer_id: str) -> CacheEntry | None:
        """The cached entry for a layer, or None if it was never fetched."""
        return self._entries.get(layer_id)

    def forget(self, layer_id: str) -> None:
        """Drop a layer's cached data."""
        self._entries.pop(layer_id, None)
        self._locks.pop(layer_id, None)

    def clear(self) -> None:
        """Drop everything."""
        self._entries.clear()
        self._locks.clear()

    def _wait_seconds(self, layer: LayerDefinition, entry: CacheEntry) -> float:
        settings = get_maps_settings()
        interval = layer.refresh_seconds or settings.feed_refresh_seconds
        if entry.attempt_failed:
            return min(interval, settings.feed_retry_seconds)
        return interval

    def is_fresh(self, layer: LayerDefinition) -> bool:
        """True when the last attempt is recent enough that no fetch is due."""
        entry = self._entries.get(layer.id)
        if entry is None or entry.attempted_at is None:
            return False
        return self.clock() - entry.attempted_at < self._wait_seconds(layer, entry)

    async def refresh(self, layer: LayerDefinition, *, force: bool = False) -> CacheEntry:
        """Fetch the layer's feed if it is due (or ``force``), and return its entry.

        Concurrent calls for one layer share a single fetch. A failed fetch
        is recorded on the entry and never raised here; :meth:`get` decides
        whether a caller sees an error.
        """
        lock = self._locks.setdefault(layer.id, asyncio.Lock())
        async with lock:
            entry = self._entries.setdefault(layer.id, CacheEntry())
            if not force and self.is_fresh(layer):
                return entry
            entry.attempted_at = self.clock()
            try:
                data = await self.fetcher_factory().fetch(layer.source)
            except FeedError as exc:
                logger.warning("maps.feed_failed layer=%s reason=%s", layer.id, exc)
                entry.error = str(exc)
                entry.attempt_failed = True
                return entry
            entry.data = data
            entry.fetched_at = datetime.now(UTC)
            entry.error = None
            entry.attempt_failed = False
            entry.index = None
            return entry

    async def get(self, layer: LayerDefinition) -> CacheEntry:
        """Return the layer's entry, refreshing it first if due.

        Raises :class:`FeedError` when there is no data at all (the feed has
        never been fetched successfully).
        """
        entry = await self.refresh(layer)
        if entry.data is None:
            raise FeedError(entry.error or "The feed has no data yet.")
        return entry


#: The process-wide cache the routes use.
default_cache = FeedCache()


def _resolve(layer: LayerDefinition | str) -> LayerDefinition:
    if isinstance(layer, LayerDefinition):
        return layer
    found = get_layer(layer)
    if found is None:
        msg = f"No map layer is registered with id {layer!r}."
        raise LayerNotFoundError(msg)
    return found


async def refresh(layer: LayerDefinition | str, *, force: bool = False) -> CacheEntry:
    """Refresh one layer in the process-wide cache. The hook for a future scheduler."""
    return await default_cache.refresh(_resolve(layer), force=force)


async def get_layer_data(layer: LayerDefinition | str) -> CacheEntry:
    """Return one layer's cached entry from the process-wide cache, refreshing if due."""
    return await default_cache.get(_resolve(layer))
