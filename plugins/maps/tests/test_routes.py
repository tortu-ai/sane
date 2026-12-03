"""The plugin loads through Sane's real plugin host and serves its routes."""

from __future__ import annotations

import importlib.metadata
import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from sane_core.auth.deps import get_current_user
from sane_core.errors import register_exception_handlers
from sane_core.plugins import loader

from sane_plugin_maps import (
    GeoJSONUrlSource,
    InlineSource,
    LayerDefinition,
    LayerKind,
    LegendEntry,
    StyleHints,
    register_layer,
)
from sane_plugin_maps.cache import default_cache
from sane_plugin_maps.feeds import FeedFetcher
from sane_plugin_maps.plugin import MapsPlugin
from tests.helpers import PUBLIC_HOST, collection, feature, square

BASE = "/api/v1/plugins/maps"
LAT = 47.6


def _maps_entry_points() -> list:
    return [
        ep
        for ep in importlib.metadata.entry_points(group=loader.ENTRY_POINT_GROUP)
        if ep.name == "maps"
    ]


def _pyproject(tmp_path: Path, pins: dict[str, str]) -> Path:
    lines = ["[tool.sane]", "", "[tool.sane.plugins]"]
    lines += [f'"{name}" = "{version}"' for name, version in pins.items()]
    path = tmp_path / "pyproject.toml"
    path.write_text("\n".join(lines) + "\n")
    return path


@pytest.fixture
def host() -> Iterator[None]:
    loader.reset_for_testing()
    yield
    loader.reset_for_testing()


def _app(tmp_path: Path, *, signed_in: bool = True) -> tuple[FastAPI, list]:
    api = APIRouter()
    statuses = loader.load_plugins(
        api,
        entry_points_provider=_maps_entry_points,
        pyproject_path=_pyproject(tmp_path, {"sane-plugin-maps": "0.1.0"}),
    )
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(api, prefix="/api/v1")
    if signed_in:
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="user-1")
    return app, statuses


@pytest.fixture
async def client(tmp_path, host) -> AsyncIterator[httpx.AsyncClient]:
    app, _ = _app(tmp_path)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.fixture
def zones() -> LayerDefinition:
    return register_layer(
        LayerDefinition(
            id="zones",
            name="Zones",
            kind=LayerKind.FILL,
            description="Test zones",
            source=InlineSource(
                collection(
                    feature(square(-117.40, LAT, 0.01), "a", level="3"),
                    feature(square(-117.37, LAT, 0.01), "b", level="1"),
                )
            ),
            style=StyleHints(color_property="level", color_map={"1": "#facc15", "3": "#dc2626"}),
            legend=[LegendEntry("Level 1", "#facc15", "1"), LegendEntry("Level 3", "#dc2626", "3")],
        )
    )


# ---------------------------------------------------------------------------
# Plugin host
# ---------------------------------------------------------------------------


def test_loads_when_pinned_and_fills_no_socket(tmp_path, host) -> None:
    _, statuses = _app(tmp_path)
    [status] = statuses
    assert status.state is loader.PluginState.LOADED
    assert status.distribution == "sane-plugin-maps"
    assert status.manifest.id == "maps"
    assert status.manifest.fulfills == []


def test_skipped_when_not_pinned(tmp_path, host) -> None:
    statuses = loader.load_plugins(
        APIRouter(),
        entry_points_provider=_maps_entry_points,
        pyproject_path=_pyproject(tmp_path, {}),
    )
    assert statuses[0].state is loader.PluginState.SKIPPED
    assert statuses[0].reason == "not_pinned"


async def test_lifecycle_hooks() -> None:
    plugin = MapsPlugin()
    await plugin.initialize()
    default_cache._entries["x"] = None  # type: ignore[assignment]
    await plugin.shutdown()
    assert default_cache.entry("x") is None


async def test_routes_need_a_signed_in_user(tmp_path, host) -> None:
    app, _ = _app(tmp_path, signed_in=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        assert (await c.get(f"{BASE}/layers")).status_code == 401


# ---------------------------------------------------------------------------
# Read routes
# ---------------------------------------------------------------------------


async def test_config_defaults_to_osm(client) -> None:
    body = (await client.get(f"{BASE}/config")).json()
    assert body == {
        "tile_url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors",
    }


async def test_config_from_env(monkeypatch, client) -> None:
    monkeypatch.setenv("MAPS_TILE_URL", "https://tiles.example.org/{z}/{x}/{y}.png")
    body = (await client.get(f"{BASE}/config")).json()
    assert body["tile_url"] == "https://tiles.example.org/{z}/{x}/{y}.png"


async def test_layers_and_legend(client, zones) -> None:
    register_layer(
        LayerDefinition(
            id="roads",
            name="Roads",
            kind=LayerKind.LINE,
            source=GeoJSONUrlSource(f"https://{PUBLIC_HOST}/roads.geojson"),
            visible=False,
        )
    )
    layers = (await client.get(f"{BASE}/layers")).json()
    assert [layer["id"] for layer in layers] == ["zones", "roads"]
    first = layers[0]
    assert first["kind"] == "fill"
    assert first["source_type"] == "inline"
    assert first["style"]["color_map"] == {"1": "#facc15", "3": "#dc2626"}
    assert first["geojson_path"] == f"{BASE}/layers/zones/geojson"
    assert first["fetched_at"] is None
    assert "url" not in json.dumps(layers[1]["style"])
    assert layers[1]["source_type"] == "geojson_url"
    assert layers[1]["visible"] is False
    assert PUBLIC_HOST not in json.dumps(layers)

    legend = (await client.get(f"{BASE}/legend")).json()
    assert legend == [
        {
            "layer_id": "zones",
            "layer_name": "Zones",
            "entries": [
                {"label": "Level 1", "color": "#facc15", "value": "1"},
                {"label": "Level 3", "color": "#dc2626", "value": "3"},
            ],
        }
    ]


async def test_geojson_route(client, zones) -> None:
    response = await client.get(f"{BASE}/layers/zones/geojson")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/geo+json")
    assert "x-maps-fetched-at" in response.headers
    assert "x-maps-stale" not in response.headers
    assert len(response.json()["features"]) == 2
    layers = (await client.get(f"{BASE}/layers")).json()
    assert layers[0]["fetched_at"] is not None


async def test_geojson_unknown_layer_uses_the_envelope(client) -> None:
    response = await client.get(f"{BASE}/layers/nope/geojson")
    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "not_found"
    assert "nope" in body["message"]
    assert body["trace_id"]


async def test_geojson_feed_down(client) -> None:
    register_layer(
        LayerDefinition(
            id="down",
            name="Down",
            kind=LayerKind.FILL,
            source=GeoJSONUrlSource(f"https://{PUBLIC_HOST}/down.geojson"),
        )
    )
    default_cache.fetcher_factory = lambda: FeedFetcher(
        transport=httpx.MockTransport(lambda _r: httpx.Response(503))
    )
    response = await client.get(f"{BASE}/layers/down/geojson")
    assert response.status_code == 502
    assert response.json()["error"] == "feed_unavailable"


async def test_geojson_serves_stale_data_with_a_flag(client) -> None:
    layer = register_layer(
        LayerDefinition(
            id="flaky",
            name="Flaky",
            kind=LayerKind.FILL,
            source=GeoJSONUrlSource(f"https://{PUBLIC_HOST}/flaky.geojson"),
        )
    )
    responses = [
        httpx.Response(200, content=json.dumps(collection()).encode()),
        httpx.Response(500),
    ]
    default_cache.fetcher_factory = lambda: FeedFetcher(
        transport=httpx.MockTransport(lambda _r: responses.pop(0))
    )
    await default_cache.refresh(layer)
    await default_cache.refresh(layer, force=True)
    response = await client.get(f"{BASE}/layers/flaky/geojson")
    assert response.status_code == 200
    assert response.headers["x-maps-stale"] == "1"
    layers = (await client.get(f"{BASE}/layers")).json()
    assert layers[0]["error"] == "The feed answered HTTP 500."


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


async def test_point_check(client, zones) -> None:
    response = await client.get(f"{BASE}/checks/point", params={"lon": -117.395, "lat": 47.605})
    assert response.status_code == 200
    body = response.json()
    assert body["matches"] == [
        {"layer_id": "zones", "feature_id": "a", "properties": {"level": "3"}}
    ]

    outside = await client.get(
        f"{BASE}/checks/point", params={"lon": -117.385, "lat": 47.605, "layers": "zones, "}
    )
    assert outside.json()["matches"] == []


async def test_point_check_validation(client, zones) -> None:
    bad = await client.get(f"{BASE}/checks/point", params={"lon": 200, "lat": 0})
    assert bad.status_code == 422
    unknown = await client.get(
        f"{BASE}/checks/point", params={"lon": 0, "lat": 0, "layers": "zones,nope"}
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"] == "not_found"


async def test_route_check(client, zones) -> None:
    crossing = await client.post(
        f"{BASE}/checks/route",
        json={"coordinates": [[-117.41, 47.605], [-117.385, 47.605]], "layers": ["zones"]},
    )
    assert crossing.status_code == 200
    body = crossing.json()
    assert body["clear"] is False
    assert body["hits"] == [
        {
            "layer_id": "zones",
            "feature_id": "a",
            "properties": {"level": "3"},
            "crosses": True,
            "distance_m": 0.0,
        }
    ]

    near = await client.post(
        f"{BASE}/checks/route",
        json={"coordinates": [[-117.388, 47.59], [-117.388, 47.62, 0]], "buffer_m": 200},
    )
    near_body = near.json()
    assert near_body["buffer_m"] == 200
    assert [(h["feature_id"], h["crosses"]) for h in near_body["hits"]] == [("a", False)]

    clear = await client.post(
        f"{BASE}/checks/route", json={"coordinates": [[10, 10], [10.1, 10.1]], "buffer_m": 50}
    )
    assert clear.json() == {"clear": True, "buffer_m": 50.0, "hits": []}


@pytest.mark.parametrize(
    "payload",
    [
        {"coordinates": [[0, 0]]},
        {"coordinates": [[0, 0], [181, 0]]},
        {"coordinates": [[0, 0], [0, 91]]},
        {"coordinates": [[0, 0], [1, 1]], "buffer_m": -1},
        {"coordinates": [[0, 0], [1, 1]], "buffer_m": 1_000_000},
    ],
)
async def test_route_check_validation(client, zones, payload) -> None:
    response = await client.post(f"{BASE}/checks/route", json=payload)
    assert response.status_code == 422


async def test_route_check_needs_two_different_points(client, zones) -> None:
    response = await client.post(f"{BASE}/checks/route", json={"coordinates": [[1, 1], [1, 1]]})
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"
