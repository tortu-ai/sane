// SPDX-License-Identifier: Apache-2.0
"use client";

/**
 * <MapView> — a MapLibre map with OpenStreetMap raster tiles, the maps
 * plugin's layers, per-layer toggles and a legend.
 *
 * Shared component: it moves to @tortu-ai/sane-ui once that package exists.
 * maplibre-gl needs a browser (WebGL), so it is imported inside an effect
 * and never runs during server rendering.
 */

import "maplibre-gl/dist/maplibre-gl.css";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as MapLibreMap, MapOptions, AddLayerObject } from "maplibre-gl";

import { layerGeoJsonUrl, type MapLayer } from "@/lib/api/maps";
import {
  buildBaseStyle,
  initialVisibility,
  layerSpecs,
  legendSections,
  resolveTileConfig,
  sourceId,
} from "@/lib/maps/style";

import { LayerToggles } from "./Layer_Toggles";
import { MapLegend } from "./Map_Legend";

export interface MapViewProps {
  /** Layers from the maps plugin (`listMapLayers()`), drawn in this order. */
  layers: MapLayer[];
  /** Starting centre as [longitude, latitude]. */
  center?: [number, number];
  zoom?: number;
  /** Raster tile URL template; defaults to NEXT_PUBLIC_MAPS_TILE_URL, then OSM. */
  tileUrl?: string;
  /** Tile credit; OSM tiles always keep "© OpenStreetMap contributors". */
  attribution?: string;
  /** Where the map fetches a layer's GeoJSON; defaults to the plugin's cached feed. */
  dataUrl?: (layer: MapLayer) => string;
  /** Called with the clicked point, e.g. to run a point-in-zone check. */
  onMapClick?: (point: { lon: number; lat: number }) => void;
  showToggles?: boolean;
  showLegend?: boolean;
  className?: string;
}

export function MapView({
  layers,
  center = [0, 20],
  zoom = 2,
  tileUrl,
  attribution,
  dataUrl = layerGeoJsonUrl,
  onMapClick,
  showToggles = true,
  showLegend = true,
  className = "",
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [ready, setReady] = useState(false);
  const [visibility, setVisibility] = useState<Record<string, boolean>>(() =>
    initialVisibility(layers),
  );
  const tiles = useMemo(
    () => resolveTileConfig({ tileUrl, attribution }),
    [tileUrl, attribution],
  );

  // Keep the first centre/zoom and the latest click handler without
  // rebuilding the map when they change.
  const startView = useRef({ center, zoom });
  const clickRef = useRef(onMapClick);
  useEffect(() => {
    clickRef.current = onMapClick;
  }, [onMapClick]);

  // Create the map once per tile setting.
  useEffect(() => {
    let cancelled = false;
    let map: MapLibreMap | null = null;
    void import("maplibre-gl").then(({ Map, NavigationControl }) => {
      if (cancelled || !containerRef.current) return;
      const options: MapOptions = {
        container: containerRef.current,
        style: buildBaseStyle(tiles) as MapOptions["style"],
        center: startView.current.center,
        zoom: startView.current.zoom,
        attributionControl: { compact: false },
        // The plugin's GeoJSON routes need the session cookie.
        transformRequest: (url) =>
          url.includes("/api/v1/plugins/maps/") ? { url, credentials: "include" } : { url },
      };
      map = new Map(options);
      map.addControl(new NavigationControl(), "top-right");
      map.on("click", (event) => {
        clickRef.current?.({ lon: event.lngLat.lng, lat: event.lngLat.lat });
      });
      map.on("load", () => {
        if (!cancelled) setReady(true);
      });
      mapRef.current = map;
    });
    return () => {
      cancelled = true;
      setReady(false);
      map?.remove();
      mapRef.current = null;
    };
  }, [tiles]);

  // Add any layer the map doesn't have yet.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    for (const layer of layers) {
      const id = sourceId(layer);
      if (!map.getSource(id)) {
        map.addSource(id, { type: "geojson", data: dataUrl(layer) });
      }
      for (const spec of layerSpecs(layer, visibility[layer.id] ?? layer.visible)) {
        if (!map.getLayer(spec.id)) map.addLayer(spec as AddLayerObject);
      }
    }
    // visibility is applied by the effect below; adding layers only needs
    // the value at the time they are added.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, layers, dataUrl]);

  // Show or hide layers as the toggles change.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    for (const layer of layers) {
      const value = (visibility[layer.id] ?? layer.visible) ? "visible" : "none";
      for (const spec of layerSpecs(layer)) {
        if (map.getLayer(spec.id)) map.setLayoutProperty(spec.id, "visibility", value);
      }
    }
  }, [ready, layers, visibility]);

  const legend = legendSections(layers, visibility);

  return (
    <div className={`relative min-h-[320px] ${className}`}>
      <div
        ref={containerRef}
        role="region"
        aria-label="Map"
        className="absolute inset-0"
        data-tile-url={tiles.tileUrl}
      />
      {(showToggles || showLegend) && (
        <div className="absolute left-2 top-2 z-10 flex max-h-[calc(100%-3rem)] w-56 flex-col gap-2 overflow-y-auto">
          {showToggles && (
            <LayerToggles
              layers={layers}
              visibility={visibility}
              onToggle={(id, visible) => setVisibility((prev) => ({ ...prev, [id]: visible }))}
            />
          )}
          {showLegend && <MapLegend sections={legend} />}
        </div>
      )}
    </div>
  );
}
