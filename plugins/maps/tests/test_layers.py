"""Layer definitions and the layer registry."""

from __future__ import annotations

import pytest

from sane_plugin_maps import (
    ArcGISSource,
    GeoJSONUrlSource,
    InlineSource,
    LayerDefinition,
    LayerKind,
    LegendEntry,
    StyleHints,
    get_layer,
    list_layers,
    register_layer,
    unregister_layer,
)
from sane_plugin_maps.cache import CacheEntry, default_cache
from tests.helpers import collection


def _layer(layer_id: str = "zones", **kwargs) -> LayerDefinition:
    return LayerDefinition(
        id=layer_id,
        name="Zones",
        kind=LayerKind.FILL,
        source=InlineSource(collection()),
        **kwargs,
    )


def test_register_get_list_unregister() -> None:
    a = register_layer(_layer("a"))
    b = register_layer(_layer("b"))
    assert get_layer("a") is a
    assert list_layers() == [a, b]
    default_cache._entries["a"] = CacheEntry()
    unregister_layer("a")
    assert get_layer("a") is None
    assert default_cache.entry("a") is None
    unregister_layer("missing")  # no error
    assert list_layers() == [b]


def test_duplicate_id_is_an_error() -> None:
    register_layer(_layer("a"))
    with pytest.raises(ValueError, match="already registered"):
        register_layer(_layer("a"))


@pytest.mark.parametrize("bad", ["", "Zones", "has space", "x" * 65, "-lead"])
def test_layer_id_rules(bad: str) -> None:
    with pytest.raises(ValueError, match="Layer id"):
        _layer(bad)


def test_refresh_seconds_must_be_positive() -> None:
    with pytest.raises(ValueError, match="refresh_seconds"):
        _layer(refresh_seconds=0)


def test_style_and_legend_defaults() -> None:
    layer = _layer(
        style=StyleHints(color_property="level", color_map={"1": "#ff0"}),
        legend=[LegendEntry("Level 1", "#ff0", "1")],
    )
    assert layer.style.opacity == 0.35
    assert layer.legend[0].value == "1"
    assert layer.visible is True


def test_style_rules() -> None:
    with pytest.raises(ValueError, match="opacity"):
        StyleHints(opacity=1.5)
    with pytest.raises(ValueError, match="color_property"):
        StyleHints(color_map={"a": "#000"})


def test_source_rules() -> None:
    assert GeoJSONUrlSource("https://example.org/a.geojson").type == "geojson_url"
    with pytest.raises(ValueError, match="http"):
        GeoJSONUrlSource("ftp://example.org/a.geojson")
    ok = ArcGISSource("https://example.org/arcgis/rest/services/X/FeatureServer/0")
    assert ok.type == "arcgis"
    with pytest.raises(ValueError, match="http"):
        ArcGISSource("file:///etc/FeatureServer/0")
    with pytest.raises(ValueError, match="FeatureServer"):
        ArcGISSource("https://example.org/arcgis/rest/services/X/FeatureServer")
    with pytest.raises(ValueError, match="page_size"):
        ArcGISSource("https://example.org/a/MapServer/1", page_size=0)
    assert InlineSource(collection()).type == "inline"
