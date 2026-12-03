# SPDX-License-Identifier: Apache-2.0
"""Layer definitions and the process-wide layer registry.

A layer is what the map draws and what the checks test against: an id and
name, how to draw it (``kind`` plus :class:`StyleHints`), where its features
come from (a :data:`LayerSource`) and what its legend says. The maps plugin
ships no layers of its own; an app (or another plugin built on this one)
registers them with :func:`register_layer` at startup.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field
from typing import Any

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_ARCGIS_LAYER_RE = re.compile(r"/(FeatureServer|MapServer)/\d+$")


class LayerKind(enum.StrEnum):
    """How the frontend draws a layer's features."""

    FILL = "fill"  # polygons: a filled area with an outline
    LINE = "line"  # lines
    CIRCLE = "circle"  # points


@dataclass(frozen=True)
class GeoJSONUrlSource:
    """A URL that returns a GeoJSON FeatureCollection."""

    url: str
    type: str = field(default="geojson_url", init=False)

    def __post_init__(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            msg = "A GeoJSON feed URL must start with http:// or https://"
            raise ValueError(msg)


@dataclass(frozen=True)
class ArcGISSource:
    """One ArcGIS FeatureServer or MapServer layer, read with its query API.

    ``url`` is the layer's own URL, ending ``/FeatureServer/<n>`` or
    ``/MapServer/<n>``. ``where`` filters features (ArcGIS SQL); ``out_fields``
    picks the attribute columns. ``page_size`` asks the server for that many
    features per page; left unset, the server's own limit applies and the
    adapter pages until the server says there is no more.
    """

    url: str
    where: str = "1=1"
    out_fields: str = "*"
    page_size: int | None = None
    type: str = field(default="arcgis", init=False)

    def __post_init__(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            msg = "An ArcGIS layer URL must start with http:// or https://"
            raise ValueError(msg)
        if not _ARCGIS_LAYER_RE.search(self.url.rstrip("/")):
            msg = "An ArcGIS layer URL must end with /FeatureServer/<n> or /MapServer/<n>"
            raise ValueError(msg)
        if self.page_size is not None and self.page_size < 1:
            msg = "page_size must be at least 1"
            raise ValueError(msg)


@dataclass(frozen=True)
class InlineSource:
    """Features the app supplies itself (a FeatureCollection dict); never fetched."""

    data: dict[str, Any]
    type: str = field(default="inline", init=False)


LayerSource = GeoJSONUrlSource | ArcGISSource | InlineSource


@dataclass(frozen=True)
class LegendEntry:
    """One legend row: a swatch colour and its label.

    ``value`` ties the row to a feature property value when the layer colours
    features by property (see :class:`StyleHints`).
    """

    label: str
    color: str
    value: str | None = None


@dataclass(frozen=True)
class StyleHints:
    """Drawing hints the frontend turns into map styles.

    ``color`` is the default colour. To colour features by a property, set
    ``color_property`` and map its values to colours in ``color_map``;
    features whose value is missing from the map use ``color``.
    """

    color: str = "#3b82f6"
    opacity: float = 0.35
    line_width: float = 2.0
    circle_radius: float = 6.0
    color_property: str | None = None
    color_map: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.opacity <= 1.0:
            msg = "opacity must be between 0 and 1"
            raise ValueError(msg)
        if self.color_map and not self.color_property:
            msg = "color_map needs color_property"
            raise ValueError(msg)


@dataclass(frozen=True)
class LayerDefinition:
    """One map layer. ``refresh_seconds`` overrides the plugin-wide interval."""

    id: str
    name: str
    kind: LayerKind
    source: LayerSource
    style: StyleHints = field(default_factory=StyleHints)
    legend: list[LegendEntry] = field(default_factory=list)
    description: str = ""
    visible: bool = True
    refresh_seconds: int | None = None

    def __post_init__(self) -> None:
        if not _ID_RE.fullmatch(self.id):
            msg = f"Layer id {self.id!r} must be lowercase letters, digits, '-' or '_'"
            raise ValueError(msg)
        if self.refresh_seconds is not None and self.refresh_seconds < 1:
            msg = "refresh_seconds must be at least 1"
            raise ValueError(msg)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_LAYERS: dict[str, LayerDefinition] = {}


def register_layer(layer: LayerDefinition) -> LayerDefinition:
    """Add a layer. A second layer with the same id is an error, not an overwrite."""
    if layer.id in _LAYERS:
        msg = f"Map layer {layer.id!r} is already registered"
        raise ValueError(msg)
    _LAYERS[layer.id] = layer
    return layer


def unregister_layer(layer_id: str) -> None:
    """Remove a layer if it is registered (and drop its cached data)."""
    _LAYERS.pop(layer_id, None)
    from sane_plugin_maps import cache  # noqa: PLC0415 — cache imports this module

    cache.default_cache.forget(layer_id)


def get_layer(layer_id: str) -> LayerDefinition | None:
    """Return the layer with this id, or None."""
    return _LAYERS.get(layer_id)


def list_layers() -> list[LayerDefinition]:
    """Every registered layer, in registration order."""
    return list(_LAYERS.values())


def clear_layers_for_testing() -> None:
    """Remove every layer and every cached feed."""
    for layer_id in list(_LAYERS):
        unregister_layer(layer_id)
