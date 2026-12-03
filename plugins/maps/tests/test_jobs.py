"""The feed refresh timer: a periodic task when MAPS_FEED_REFRESH_CRON is set."""

from __future__ import annotations

import json

import httpx
import pytest

from sane_plugin_maps.cache import default_cache
from sane_plugin_maps.feeds import FeedFetcher
from sane_plugin_maps.jobs import build_job_blueprint, refresh_all_feeds
from sane_plugin_maps.layers import GeoJSONUrlSource, LayerDefinition, LayerKind, register_layer
from sane_plugin_maps.plugin import MapsPlugin
from tests.helpers import PUBLIC_HOST, collection, feature, square


def _register(layer_id: str) -> LayerDefinition:
    url = f"https://{PUBLIC_HOST}/{layer_id}.geojson"
    return register_layer(
        LayerDefinition(
            id=layer_id, name=layer_id, kind=LayerKind.FILL, source=GeoJSONUrlSource(url)
        )
    )


@pytest.fixture
def requests() -> list[str]:
    """Route the default cache's fetches to a mock feed; collect the URLs asked for."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        body = collection(feature(square(0, 0), 1))
        return httpx.Response(200, content=json.dumps(body).encode())

    default_cache.fetcher_factory = lambda: FeedFetcher(transport=httpx.MockTransport(handler))
    return seen


def test_no_timer_when_the_cron_is_unset() -> None:
    assert build_job_blueprint() is None
    assert MapsPlugin.job_blueprint() is None


@pytest.mark.parametrize("cron", ["", "   "])
def test_blank_cron_is_unset(cron: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAPS_FEED_REFRESH_CRON", cron)
    assert build_job_blueprint() is None


def test_cron_registers_a_periodic_task(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAPS_FEED_REFRESH_CRON", "*/5 * * * *")
    blueprint = MapsPlugin.job_blueprint()
    assert blueprint is not None
    assert set(blueprint.tasks) == {"refresh_feeds"}
    ((task_name, _), periodic) = next(iter(blueprint.periodic_registry.periodic_tasks.items()))
    assert task_name == "refresh_feeds"
    assert periodic.cron == "*/5 * * * *"
    assert periodic.task.queueing_lock == "maps:refresh_feeds"


def test_a_bad_cron_fails_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAPS_FEED_REFRESH_CRON", "every five minutes")
    with pytest.raises(ValueError, match="MAPS_FEED_REFRESH_CRON is not a valid cron"):
        build_job_blueprint()


async def test_refresh_all_feeds_fetches_every_layer(requests: list[str]) -> None:
    _register("zones")
    _register("fires")
    assert await refresh_all_feeds() == 2
    # Forced: a second run fetches again even though the data is fresh.
    assert await refresh_all_feeds() == 2
    assert sorted(requests) == ["/fires.geojson"] * 2 + ["/zones.geojson"] * 2
    assert default_cache.entry("zones").data is not None


async def test_the_task_refreshes_the_feeds(
    requests: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAPS_FEED_REFRESH_CRON", "* * * * * */30")
    _register("zones")
    blueprint = build_job_blueprint()
    assert blueprint is not None
    await blueprint.tasks["refresh_feeds"](timestamp=1_700_000_000)
    assert requests == ["/zones.geojson"]
