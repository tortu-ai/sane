// SPDX-License-Identifier: Apache-2.0
/**
 * Pure helpers behind the <MapView> component: base-map tile settings,
 * MapLibre layer specs built from the maps plugin's layer definitions, and
 * the legend. Kept free of maplibre-gl and React so they test in Node.
 */

import type { LayerStyle, LegendEntry, MapLayer } from "@/lib/api/maps";

/**
 * OpenStreetMap's public raster tiles. Fine for development and light use,
 * but OSM's tile usage policy rules out heavy production traffic: a busy app
 * should set NEXT_PUBLIC_MAPS_TILE_URL (or pass `tileUrl`) to its own or a
 * paid tile server.
 */
export const OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
/** OSM's licence requires this credit wherever its tiles are shown. */
export const OSM_ATTRIBUTION = "© OpenStreetMap contributors";

export interface TileConfig {
  tileUrl: string;
  attribution: string;
}

/**
 * Tile settings: explicit values first, then NEXT_PUBLIC_MAPS_TILE_URL /
 * NEXT_PUBLIC_MAPS_TILE_ATTRIBUTION, then OSM. Tiles served from
 * openstreetmap.org always carry the OSM credit, even if the configured
 * attribution leaves it out.
 */
export function resolveTileConfig(overrides: Partial<TileConfig> = {}): TileConfig {
  const tileUrl =
    overrides.tileUrl || process.env.NEXT_PUBLIC_MAPS_TILE_URL || OSM_TILE_URL;
  let attribution =
    overrides.attribution ??
    process.env.NEXT_PUBLIC_MAPS_TILE_ATTRIBUTION ??
    (tileUrl === OSM_TILE_URL ? OSM_ATTRIBUTION : "");
  if (isOsmTileUrl(tileUrl) && !attribution.includes("OpenStreetMap")) {
    attribution = attribution ? `${OSM_ATTRIBUTION} | ${attribution}` : OSM_ATTRIBUTION;
  }
  return { tileUrl, attribution };
}

function isOsmTileUrl(url: string): boolean {
  try {
    const host = new URL(url.replace(/[{}]/g, "")).hostname;
    return host === "openstreetmap.org" || host.endsWith(".openstreetmap.org");
  } catch {
    return false;
  }
}

export const BASEMAP_SOURCE_ID = "basemap";

/** A MapLibre style (spec v8) with one raster base map and nothing else. */
export function buildBaseStyle(tiles: TileConfig) {
  return {
    version: 8 as const,
    sources: {
      [BASEMAP_SOURCE_ID]: {
        type: "raster" as const,
        tiles: [tiles.tileUrl],
        tileSize: 256,
        maxzoom: 19,
        attribution: tiles.attribution,
      },
    },
    layers: [{ id: BASEMAP_SOURCE_ID, type: "raster" as const, source: BASEMAP_SOURCE_ID }],
  };
}

export function sourceId(layer: Pick<MapLayer, "id">): string {
  return `maps-${layer.id}`;
}

/**
 * The colour a layer's features are drawn in: a fixed colour, or a MapLibre
 * `match` expression on `color_property` when the layer colours by value.
 */
export function colorExpression(style: LayerStyle): string | unknown[] {
  const pairs = Object.entries(style.color_map);
  if (!style.color_property || pairs.length === 0) return style.color;
  return [
    "match",
    ["to-string", ["get", style.color_property]],
    ...pairs.flat(),
    style.color,
  ];
}

export interface MapLayerSpec {
  id: string;
  type: "fill" | "line" | "circle";
  source: string;
  layout: { visibility: "visible" | "none" };
  paint: Record<string, unknown>;
}

/** The MapLibre layers that draw one maps-plugin layer. */
export function layerSpecs(layer: MapLayer, visible = layer.visible): MapLayerSpec[] {
  const source = sourceId(layer);
  const layout = { visibility: visible ? ("visible" as const) : ("none" as const) };
  const color = colorExpression(layer.style);
  const { opacity, line_width: lineWidth, circle_radius: radius } = layer.style;
  switch (layer.kind) {
    case "fill":
      return [
        {
          id: `${source}-fill`,
          type: "fill",
          source,
          layout,
          paint: { "fill-color": color, "fill-opacity": opacity },
        },
        {
          id: `${source}-outline`,
          type: "line",
          source,
          layout,
          paint: { "line-color": color, "line-width": lineWidth },
        },
      ];
    case "line":
      return [
        {
          id: `${source}-line`,
          type: "line",
          source,
          layout,
          paint: { "line-color": color, "line-width": lineWidth },
        },
      ];
    case "circle":
      return [
        {
          id: `${source}-circle`,
          type: "circle",
          source,
          layout,
          paint: {
            "circle-color": color,
            "circle-radius": radius,
            "circle-opacity": Math.max(opacity, 0.6),
            "circle-stroke-color": "#ffffff",
            "circle-stroke-width": 1,
          },
        },
      ];
  }
}

/** Starting on/off state for each layer, from its `visible` flag. */
export function initialVisibility(layers: MapLayer[]): Record<string, boolean> {
  return Object.fromEntries(layers.map((layer) => [layer.id, layer.visible]));
}

export interface LegendSection {
  layerId: string;
  layerName: string;
  entries: LegendEntry[];
}

/**
 * Legend rows for the layers that are switched on. A layer without its own
 * legend entries gets one row: its name in its colour.
 */
export function legendSections(
  layers: MapLayer[],
  visibility: Record<string, boolean>,
): LegendSection[] {
  return layers
    .filter((layer) => visibility[layer.id] ?? layer.visible)
    .map((layer) => ({
      layerId: layer.id,
      layerName: layer.name,
      entries: layer.legend.length
        ? layer.legend
        : [{ label: layer.name, color: layer.style.color, value: null }],
    }));
}
