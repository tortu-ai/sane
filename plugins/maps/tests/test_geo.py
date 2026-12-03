"""Point-in-zone and route checks."""

from __future__ import annotations

import pytest

from sane_plugin_maps.geo import FeatureIndex, point_in_zones, route_check
from tests.helpers import collection, feature, square

# Two 0.01-degree squares near Spokane's latitude (~47.6 N): about 1.1 km tall
# and 0.75 km wide. Zone B sits 0.02 degrees east of zone A.
LAT = 47.6
ZONE_A = square(-117.40, LAT, 0.01)
ZONE_B = square(-117.37, LAT, 0.01)


@pytest.fixture
def index() -> FeatureIndex:
    return FeatureIndex(
        collection(
            feature(ZONE_A, "a", level="3"),
            feature(ZONE_B, 42, level="1"),
            feature(None, "no-geometry"),
            feature({"type": "Polygon", "coordinates": "nonsense"}, "bad"),
            feature({"type": "Polygon", "coordinates": []}, "empty"),
            {"type": "Feature", "geometry": "x"},
        )
    )


def test_index_skips_unusable_geometry(index) -> None:
    assert len(index) == 2
    assert [f.feature_id for f in index.features] == ["a", "42"]


def test_feature_id_falls_back_to_position() -> None:
    idx = FeatureIndex(collection({"type": "Feature", "geometry": ZONE_A, "properties": None}))
    assert idx.features[0].feature_id == "0"
    assert idx.features[0].properties == {}


def test_point_inside(index) -> None:
    matches = point_in_zones(index, -117.395, LAT + 0.005)
    assert [(m.feature_id, m.properties["level"]) for m in matches] == [("a", "3")]


def test_point_outside(index) -> None:
    assert point_in_zones(index, -117.385, LAT + 0.005) == []


def test_point_on_boundary_counts(index) -> None:
    assert [m.feature_id for m in point_in_zones(index, -117.40, LAT + 0.005)] == ["a"]


def test_self_intersecting_polygon_is_repaired() -> None:
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]]}
    idx = FeatureIndex(collection(feature(bowtie, "bow")))
    assert idx.features[0].geometry.is_valid
    assert [m.feature_id for m in point_in_zones(idx, 0.2, 1.0)] == ["bow"]


def test_route_crossing_a_zone(index) -> None:
    route = [(-117.41, LAT + 0.005), (-117.385, LAT + 0.005)]
    hits = route_check(index, route)
    assert [(h.feature_id, h.crosses, h.distance_m) for h in hits] == [("a", True, 0.0)]


def test_route_near_a_zone_within_the_buffer(index) -> None:
    # Runs north-south 0.002 degrees (~150 m) east of zone A's east edge.
    route = [(-117.388, LAT - 0.01), (-117.388, LAT + 0.02)]
    assert route_check(index, route, buffer_m=0) == []
    hits = route_check(index, route, buffer_m=200)
    assert len(hits) == 1
    hit = hits[0]
    assert hit.feature_id == "a"
    assert hit.crosses is False
    assert 140 < hit.distance_m < 160


def test_route_hits_are_nearest_first(index) -> None:
    # Crosses zone B and passes ~150 m east of zone A.
    route = [(-117.388, LAT + 0.005), (-117.36, LAT + 0.005)]
    hits = route_check(index, route, buffer_m=500)
    assert [(h.feature_id, h.crosses) for h in hits] == [("42", True), ("a", False)]


def test_route_far_away(index) -> None:
    assert route_check(index, [(10.0, 10.0), (10.1, 10.1)], buffer_m=1000) == []
