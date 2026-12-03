# SPDX-License-Identifier: Apache-2.0
"""Point-in-zone and route checks on shapely.

Coordinates are GeoJSON order, ``[longitude, latitude]`` in WGS 84.
Containment is tested in degrees, which is exact for "is this point inside
this polygon". Distances are measured in metres on a local flat projection
centred on the route, which is accurate to well under 1% over the tens of
kilometres a route check is for; it is not meant for continent-wide lines.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import shapely
from shapely import STRtree, box
from shapely.geometry import LineString, Point, shape
from shapely.geometry.base import BaseGeometry

EARTH_RADIUS_M = 6_371_008.8
_M_PER_DEG = math.pi * EARTH_RADIUS_M / 180.0


@dataclass(frozen=True)
class IndexedFeature:
    """One feature with a usable geometry."""

    feature_id: str
    properties: dict[str, Any]
    geometry: BaseGeometry


class FeatureIndex:
    """A layer's features, parsed once and indexed for spatial queries.

    Features with no geometry, or one shapely can't read, are skipped.
    """

    def __init__(self, collection: dict[str, Any]) -> None:
        self.features: list[IndexedFeature] = []
        for position, feature in enumerate(collection.get("features", [])):
            geometry = _parse_geometry(feature.get("geometry"))
            if geometry is None:
                continue
            raw_id = feature.get("id")
            properties = feature.get("properties")
            self.features.append(
                IndexedFeature(
                    feature_id=str(raw_id) if raw_id is not None else str(position),
                    properties=properties if isinstance(properties, dict) else {},
                    geometry=geometry,
                )
            )
        self.tree = STRtree([f.geometry for f in self.features])

    def __len__(self) -> int:
        return len(self.features)


def _parse_geometry(raw: Any) -> BaseGeometry | None:
    if not isinstance(raw, dict):
        return None
    try:
        geometry = shape(raw)
    except Exception:  # shapely raises several types for malformed GeoJSON
        return None
    if geometry.is_empty:
        return None
    if not geometry.is_valid:
        # Self-intersecting rings are common in published zone feeds.
        # make_valid keeps every part (buffer(0) can drop one lobe of a bowtie).
        geometry = shapely.make_valid(geometry)
    return geometry


@dataclass(frozen=True)
class PointMatch:
    feature_id: str
    properties: dict[str, Any]


def point_in_zones(index: FeatureIndex, lon: float, lat: float) -> list[PointMatch]:
    """Every feature that contains the point (a point on a boundary counts)."""
    point = Point(lon, lat)
    hits = sorted(int(i) for i in index.tree.query(point, predicate="intersects"))
    return [PointMatch(index.features[i].feature_id, index.features[i].properties) for i in hits]


@dataclass(frozen=True)
class RouteHit:
    feature_id: str
    properties: dict[str, Any]
    crosses: bool  # the route touches or passes through the feature
    distance_m: float  # 0 when it crosses


def route_check(
    index: FeatureIndex, coordinates: list[tuple[float, float]], buffer_m: float = 0.0
) -> list[RouteHit]:
    """Features the route crosses, or passes within ``buffer_m`` metres of.

    Hits are ordered nearest first.
    """
    route = LineString(coordinates)
    origin_lat = route.centroid.y
    # Pre-filter on bounding boxes widened by the buffer, in degrees. Longitude
    # degrees shrink toward the poles, so widen by the smallest cosine the
    # route reaches.
    max_abs_lat = max(abs(lat) for _, lat in coordinates)
    cos_lat = max(math.cos(math.radians(min(max_abs_lat + 1.0, 89.0))), 1e-6)
    pad_lat = buffer_m / _M_PER_DEG
    pad_lon = buffer_m / (_M_PER_DEG * cos_lat)
    minx, miny, maxx, maxy = route.bounds
    candidates = index.tree.query(
        box(minx - pad_lon, miny - pad_lat, maxx + pad_lon, maxy + pad_lat)
    )

    route_m = _to_metres(route, origin_lat)
    hits: list[RouteHit] = []
    for i in sorted(int(c) for c in candidates):
        feature = index.features[i]
        if route.intersects(feature.geometry):
            hits.append(RouteHit(feature.feature_id, feature.properties, True, 0.0))
            continue
        distance = route_m.distance(_to_metres(feature.geometry, origin_lat))
        if distance <= buffer_m:
            hits.append(RouteHit(feature.feature_id, feature.properties, False, distance))
    hits.sort(key=lambda h: h.distance_m)
    return hits


def _to_metres(geometry: BaseGeometry, origin_lat: float) -> BaseGeometry:
    """Project lon/lat degrees to metres on a plane tangent at ``origin_lat``."""
    scale = [_M_PER_DEG * math.cos(math.radians(origin_lat)), _M_PER_DEG]
    return shapely.transform(geometry, lambda coords: coords * scale)
