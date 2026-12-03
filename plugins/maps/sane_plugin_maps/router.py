# SPDX-License-Identifier: Apache-2.0
"""HTTP routes, mounted by the plugin host at ``/api/v1/plugins/maps``.

All routes are read-only and need a signed-in user. The route check is a
POST only because a route line can be too long for a query string; it
changes nothing.

Errors use Sane's shared ``{error, message, hint?, trace_id}`` envelope. The
routes return it directly rather than raising, because the plugin host's
route boundary turns any non-HTTP exception into a generic 500.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sane_core.auth.deps import CurrentUser
from sane_core.errors import SaneError, error_response

from sane_plugin_maps.cache import CacheEntry, default_cache
from sane_plugin_maps.config import get_maps_settings
from sane_plugin_maps.errors import CheckInputError, LayerNotFoundError
from sane_plugin_maps.geo import FeatureIndex, point_in_zones, route_check
from sane_plugin_maps.layers import LayerDefinition, get_layer, list_layers

router = APIRouter()

MAX_ROUTE_POINTS = 10_000
MAX_BUFFER_M = 100_000.0

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Wire models
# ---------------------------------------------------------------------------


class TileConfigPublic(BaseModel):
    tile_url: str
    attribution: str


class LegendEntryPublic(BaseModel):
    label: str
    color: str
    value: str | None = None


class StyleHintsPublic(BaseModel):
    color: str
    opacity: float
    line_width: float
    circle_radius: float
    color_property: str | None = None
    color_map: dict[str, str] = {}


class LayerPublic(BaseModel):
    """A layer as the frontend sees it. Feed URLs are not exposed."""

    id: str
    name: str
    description: str
    kind: Literal["fill", "line", "circle"]
    source_type: Literal["geojson_url", "arcgis", "inline"]
    visible: bool
    style: StyleHintsPublic
    legend: list[LegendEntryPublic]
    geojson_path: str
    fetched_at: datetime | None = None
    error: str | None = None


class LegendGroupPublic(BaseModel):
    layer_id: str
    layer_name: str
    entries: list[LegendEntryPublic]


class PointMatchPublic(BaseModel):
    layer_id: str
    feature_id: str
    properties: dict[str, Any]


class PointCheckPublic(BaseModel):
    lon: float
    lat: float
    matches: list[PointMatchPublic]


Coordinate = Annotated[list[float], Field(min_length=2, max_length=3)]


class RouteCheckRequest(BaseModel):
    """A route as GeoJSON-order ``[lon, lat]`` pairs and a distance in metres."""

    coordinates: list[Coordinate] = Field(min_length=2, max_length=MAX_ROUTE_POINTS)
    buffer_m: float = Field(default=0.0, ge=0.0, le=MAX_BUFFER_M)
    layers: list[str] | None = None

    @field_validator("coordinates")
    @classmethod
    def _in_range(cls, value: list[list[float]]) -> list[list[float]]:
        for lon, lat, *_ in value:
            _check_lon_lat(lon, lat)
        return value


class RouteHitPublic(BaseModel):
    layer_id: str
    feature_id: str
    properties: dict[str, Any]
    crosses: bool
    distance_m: float


class RouteCheckPublic(BaseModel):
    clear: bool
    buffer_m: float
    hits: list[RouteHitPublic]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _check_lon_lat(lon: float, lat: float) -> None:
    if not -180.0 <= lon <= 180.0:
        msg = "Longitude must be between -180 and 180."
        raise ValueError(msg)
    if not -90.0 <= lat <= 90.0:
        msg = "Latitude must be between -90 and 90."
        raise ValueError(msg)


def _layer_public(layer: LayerDefinition) -> LayerPublic:
    entry = default_cache.entry(layer.id)
    return LayerPublic(
        id=layer.id,
        name=layer.name,
        description=layer.description,
        kind=layer.kind.value,
        source_type=layer.source.type,  # type: ignore[arg-type]
        visible=layer.visible,
        style=StyleHintsPublic(
            color=layer.style.color,
            opacity=layer.style.opacity,
            line_width=layer.style.line_width,
            circle_radius=layer.style.circle_radius,
            color_property=layer.style.color_property,
            color_map=dict(layer.style.color_map),
        ),
        legend=[
            LegendEntryPublic(label=e.label, color=e.color, value=e.value) for e in layer.legend
        ],
        geojson_path=f"/api/v1/plugins/maps/layers/{layer.id}/geojson",
        fetched_at=entry.fetched_at if entry else None,
        error=entry.error if entry else None,
    )


def _require_layer(layer_id: str) -> LayerDefinition:
    layer = get_layer(layer_id)
    if layer is None:
        msg = f"No map layer is registered with id {layer_id!r}."
        raise LayerNotFoundError(msg)
    return layer


def _selected_layers(ids: list[str] | None) -> list[LayerDefinition]:
    if not ids:
        return list_layers()
    return [_require_layer(layer_id) for layer_id in dict.fromkeys(ids)]


def _parse_layer_ids(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    return [part.strip() for part in raw.split(",") if part.strip()] or None


async def _index_for(layer: LayerDefinition) -> FeatureIndex:
    entry: CacheEntry = await default_cache.get(layer)
    if entry.index is None:
        entry.index = FeatureIndex(entry.data or {})
    return entry.index


async def _enveloped(call: Callable[[], Awaitable[T]]) -> T | JSONResponse:
    """Run ``call``; turn a :class:`SaneError` into the shared envelope."""
    try:
        return await call()
    except SaneError as exc:
        return error_response(exc.slug, str(exc), status=exc.status, hint=exc.hint)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/config", response_model=TileConfigPublic, summary="Base map tile settings")
async def get_config(_user: CurrentUser) -> TileConfigPublic:
    settings = get_maps_settings()
    return TileConfigPublic(tile_url=settings.tile_url, attribution=settings.tile_attribution)


@router.get("/layers", response_model=list[LayerPublic], summary="List map layers")
async def get_layers(_user: CurrentUser) -> list[LayerPublic]:
    return [_layer_public(layer) for layer in list_layers()]


@router.get("/legend", response_model=list[LegendGroupPublic], summary="Legend for every layer")
async def get_legend(_user: CurrentUser) -> list[LegendGroupPublic]:
    return [
        LegendGroupPublic(
            layer_id=layer.id,
            layer_name=layer.name,
            entries=[
                LegendEntryPublic(label=e.label, color=e.color, value=e.value) for e in layer.legend
            ],
        )
        for layer in list_layers()
        if layer.legend
    ]


@router.get(
    "/layers/{layer_id}/geojson",
    summary="A layer's features as a cached GeoJSON FeatureCollection",
    responses={404: {"description": "Unknown layer"}, 502: {"description": "Feed unavailable"}},
)
async def get_layer_geojson(layer_id: str, _user: CurrentUser) -> Response:
    async def run() -> Response:
        layer = _require_layer(layer_id)
        entry = await default_cache.get(layer)
        headers = {"Cache-Control": "private, max-age=60"}
        if entry.fetched_at is not None:
            headers["X-Maps-Fetched-At"] = entry.fetched_at.isoformat()
        if entry.error is not None:
            headers["X-Maps-Stale"] = "1"
        return JSONResponse(entry.data, headers=headers, media_type="application/geo+json")

    return await _enveloped(run)


@router.get(
    "/checks/point",
    response_model=PointCheckPublic,
    summary="Which features contain a point",
    responses={404: {"description": "Unknown layer"}, 502: {"description": "Feed unavailable"}},
)
async def check_point(
    _user: CurrentUser,
    lon: Annotated[float, Query(ge=-180.0, le=180.0)],
    lat: Annotated[float, Query(ge=-90.0, le=90.0)],
    layers: Annotated[
        str | None, Query(description="Comma-separated layer ids; all layers if omitted.")
    ] = None,
) -> PointCheckPublic | JSONResponse:
    async def run() -> PointCheckPublic:
        matches: list[PointMatchPublic] = []
        for layer in _selected_layers(_parse_layer_ids(layers)):
            index = await _index_for(layer)
            matches.extend(
                PointMatchPublic(
                    layer_id=layer.id, feature_id=m.feature_id, properties=m.properties
                )
                for m in point_in_zones(index, lon, lat)
            )
        return PointCheckPublic(lon=lon, lat=lat, matches=matches)

    return await _enveloped(run)


@router.post(
    "/checks/route",
    response_model=RouteCheckPublic,
    summary="Does a route cross or pass near any feature",
    responses={404: {"description": "Unknown layer"}, 502: {"description": "Feed unavailable"}},
)
async def check_route(
    payload: RouteCheckRequest, _user: CurrentUser
) -> RouteCheckPublic | JSONResponse:
    async def run() -> RouteCheckPublic:
        coordinates = [(c[0], c[1]) for c in payload.coordinates]
        if len(set(coordinates)) < 2:
            msg = "A route needs at least two different points."
            raise CheckInputError(msg)
        hits: list[RouteHitPublic] = []
        for layer in _selected_layers(payload.layers):
            index = await _index_for(layer)
            hits.extend(
                RouteHitPublic(
                    layer_id=layer.id,
                    feature_id=h.feature_id,
                    properties=h.properties,
                    crosses=h.crosses,
                    distance_m=round(h.distance_m, 1),
                )
                for h in route_check(index, coordinates, payload.buffer_m)
            )
        hits.sort(key=lambda h: h.distance_m)
        return RouteCheckPublic(clear=not hits, buffer_m=payload.buffer_m, hits=hits)

    return await _enveloped(run)
