"""Feed cache: at most one fetch per interval, behind refresh(layer)."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from sane_plugin_maps import cache as cache_module
from sane_plugin_maps.cache import FeedCache, default_cache, get_layer_data, refresh
from sane_plugin_maps.errors import FeedError, LayerNotFoundError
from sane_plugin_maps.feeds import FeedFetcher
from sane_plugin_maps.layers import GeoJSONUrlSource, LayerDefinition, LayerKind, register_layer
from tests.helpers import PUBLIC_HOST, collection, feature, square

URL = f"https://{PUBLIC_HOST}/zones.geojson"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Feed:
    """A mock feed that counts requests and can be told to fail."""

    def __init__(self) -> None:
        self.calls = 0
        self.fail = False
        self.version = 0

    def handler(self, _request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.fail:
            return httpx.Response(500)
        body = collection(feature(square(0, 0), self.version))
        return httpx.Response(200, content=json.dumps(body).encode())

    def factory(self):
        return lambda: FeedFetcher(transport=httpx.MockTransport(self.handler))


def _layer(**kwargs) -> LayerDefinition:
    return LayerDefinition(
        id="zones", name="Zones", kind=LayerKind.FILL, source=GeoJSONUrlSource(URL), **kwargs
    )


@pytest.fixture
def feed() -> Feed:
    return Feed()


@pytest.fixture
def clock() -> Clock:
    return Clock()


async def test_fetches_at_most_once_per_interval(monkeypatch, feed, clock) -> None:
    monkeypatch.setenv("MAPS_FEED_REFRESH_SECONDS", "300")
    cache = FeedCache(fetcher_factory=feed.factory(), clock=clock)
    layer = _layer()

    first = await cache.get(layer)
    assert first.data["features"][0]["id"] == 0
    assert first.fetched_at is not None
    clock.now += 299
    feed.version = 1
    again = await cache.get(layer)
    assert feed.calls == 1
    assert again.data["features"][0]["id"] == 0
    assert cache.is_fresh(layer)

    clock.now += 2
    assert not cache.is_fresh(layer)
    later = await cache.get(layer)
    assert feed.calls == 2
    assert later.data["features"][0]["id"] == 1


async def test_layer_interval_overrides_the_default(feed, clock) -> None:
    cache = FeedCache(fetcher_factory=feed.factory(), clock=clock)
    layer = _layer(refresh_seconds=10)
    await cache.refresh(layer)
    clock.now += 11
    await cache.refresh(layer)
    assert feed.calls == 2


async def test_force_refetches(feed, clock) -> None:
    cache = FeedCache(fetcher_factory=feed.factory(), clock=clock)
    layer = _layer()
    await cache.refresh(layer)
    await cache.refresh(layer, force=True)
    assert feed.calls == 2


async def test_failure_keeps_serving_old_data(monkeypatch, feed, clock) -> None:
    monkeypatch.setenv("MAPS_FEED_REFRESH_SECONDS", "300")
    monkeypatch.setenv("MAPS_FEED_RETRY_SECONDS", "60")
    cache = FeedCache(fetcher_factory=feed.factory(), clock=clock)
    layer = _layer()
    await cache.get(layer)
    feed.fail = True
    clock.now += 301
    entry = await cache.get(layer)
    assert entry.data is not None
    assert entry.error == "The feed answered HTTP 500."
    # A failed attempt is retried after the shorter retry wait.
    clock.now += 59
    await cache.get(layer)
    assert feed.calls == 2
    clock.now += 2
    feed.fail = False
    feed.version = 7
    entry = await cache.get(layer)
    assert feed.calls == 3
    assert entry.error is None
    assert entry.data["features"][0]["id"] == 7


async def test_failure_with_nothing_cached_raises(feed, clock) -> None:
    feed.fail = True
    cache = FeedCache(fetcher_factory=feed.factory(), clock=clock)
    with pytest.raises(FeedError, match="HTTP 500"):
        await cache.get(_layer())
    # Within the retry wait the error is answered from the cache.
    with pytest.raises(FeedError):
        await cache.get(_layer())
    assert feed.calls == 1


async def test_entry_without_data_or_error(clock) -> None:
    cache = FeedCache(clock=clock)
    layer = _layer()
    cache._entries[layer.id] = cache_module.CacheEntry(attempted_at=clock.now)
    with pytest.raises(FeedError, match="no data yet"):
        await cache.get(layer)


async def test_concurrent_refreshes_share_one_fetch(clock) -> None:
    calls = 0
    release = asyncio.Event()

    class SlowFetcher:
        async def fetch(self, _source):
            nonlocal calls
            calls += 1
            await release.wait()
            return collection()

    cache = FeedCache(fetcher_factory=SlowFetcher, clock=clock)
    layer = _layer()
    tasks = [asyncio.create_task(cache.refresh(layer)) for _ in range(5)]
    await asyncio.sleep(0)
    release.set()
    entries = await asyncio.gather(*tasks)
    assert calls == 1
    assert all(e is entries[0] for e in entries)


async def test_forget_and_clear(feed, clock) -> None:
    cache = FeedCache(fetcher_factory=feed.factory(), clock=clock)
    await cache.refresh(_layer())
    cache.forget("zones")
    assert cache.entry("zones") is None
    await cache.refresh(_layer())
    cache.clear()
    assert cache.entry("zones") is None


async def test_module_refresh_by_id_uses_the_default_cache(feed) -> None:
    default_cache.fetcher_factory = feed.factory()
    layer = register_layer(_layer())
    entry = await refresh("zones")
    assert entry is default_cache.entry("zones")
    assert (await get_layer_data(layer)).data == entry.data
    assert feed.calls == 1


async def test_module_refresh_unknown_id() -> None:
    with pytest.raises(LayerNotFoundError):
        await refresh("nope")
