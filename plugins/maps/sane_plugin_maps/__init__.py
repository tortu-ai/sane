# SPDX-License-Identifier: Apache-2.0
"""sane-plugin-maps: an opt-in map plugin for Sane apps.

Apps register their own layers with :func:`register_layer`; the plugin
fetches and caches each layer's feed, serves it as GeoJSON, and answers
point-in-zone and route checks against it.
"""

from sane_plugin_maps.cache import FeedCache, get_layer_data, refresh
from sane_plugin_maps.geo import FeatureIndex, point_in_zones, route_check
from sane_plugin_maps.layers import (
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

__version__ = "0.1.0"

__all__ = [
    "ArcGISSource",
    "FeatureIndex",
    "FeedCache",
    "GeoJSONUrlSource",
    "InlineSource",
    "LayerDefinition",
    "LayerKind",
    "LegendEntry",
    "StyleHints",
    "__version__",
    "get_layer",
    "get_layer_data",
    "list_layers",
    "point_in_zones",
    "refresh",
    "register_layer",
    "route_check",
    "unregister_layer",
]
