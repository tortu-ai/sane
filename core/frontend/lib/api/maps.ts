// SPDX-License-Identifier: Apache-2.0
/**
 * Maps plugin API — mirrors plugins/maps/sane_plugin_maps/router.py.
 *
 * Mounted at /api/v1/plugins/maps when an app pins sane-plugin-maps.
 */

import { api } from "./client";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const MAPS = "/api/v1/plugins/maps";

export type LayerKind = "fill" | "line" | "circle";

export interface MapTileConfig {
  tile_url: string;
  attribution: string;
}

export interface LegendEntry {
  label: string;
  color: string;
  value: string | null;
}

export interface LayerStyle {
  color: string;
  opacity: number;
  line_width: number;
  circle_radius: number;
  color_property: string | null;
  color_map: Record<string, string>;
}

export interface MapLayer {
  id: string;
  name: string;
  description: string;
  kind: LayerKind;
  source_type: "geojson_url" | "arcgis" | "inline";
  visible: boolean;
  style: LayerStyle;
  legend: LegendEntry[];
  /** Path of the layer's cached GeoJSON, relative to the API origin. */
  geojson_path: string;
  fetched_at: string | null;
  error: string | null;
}

export interface LegendGroup {
  layer_id: string;
  layer_name: string;
  entries: LegendEntry[];
}

export interface PointMatch {
  layer_id: string;
  feature_id: string;
  properties: Record<string, unknown>;
}

export interface PointCheck {
  lon: number;
  lat: number;
  matches: PointMatch[];
}

export interface RouteHit extends PointMatch {
  crosses: boolean;
  distance_m: number;
}

export interface RouteCheck {
  clear: boolean;
  buffer_m: number;
  hits: RouteHit[];
}

export function getMapConfig(): Promise<MapTileConfig> {
  return api<MapTileConfig>(`${MAPS}/config`);
}

export function listMapLayers(): Promise<MapLayer[]> {
  return api<MapLayer[]>(`${MAPS}/layers`);
}

export function getMapLegend(): Promise<LegendGroup[]> {
  return api<LegendGroup[]>(`${MAPS}/legend`);
}

/** Absolute URL of a layer's GeoJSON, for the map to fetch itself. */
export function layerGeoJsonUrl(layer: Pick<MapLayer, "geojson_path">): string {
  return `${BASE_URL}${layer.geojson_path}`;
}

/** Which features contain a point. `layers` limits the check; all layers if omitted. */
export function checkPoint(lon: number, lat: number, layers?: string[]): Promise<PointCheck> {
  const params = new URLSearchParams({ lon: String(lon), lat: String(lat) });
  if (layers?.length) params.set("layers", layers.join(","));
  return api<PointCheck>(`${MAPS}/checks/point?${params}`);
}

/** Does a route ([lon, lat] pairs) cross, or pass within `bufferM` metres of, any feature. */
export function checkRoute(
  coordinates: [number, number][],
  bufferM = 0,
  layers?: string[],
): Promise<RouteCheck> {
  return api<RouteCheck>(`${MAPS}/checks/route`, {
    method: "POST",
    body: { coordinates, buffer_m: bufferM, layers: layers ?? null },
  });
}
