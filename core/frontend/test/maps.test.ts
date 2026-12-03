import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LayerToggles } from "@/components/maps/Layer_Toggles";
import { MapLegend } from "@/components/maps/Map_Legend";
import { MapView } from "@/components/maps/Map_View";
import { checkPoint, checkRoute, layerGeoJsonUrl, type MapLayer } from "@/lib/api/maps";
import {
  OSM_ATTRIBUTION,
  OSM_TILE_URL,
  buildBaseStyle,
  colorExpression,
  initialVisibility,
  layerSpecs,
  legendSections,
  resolveTileConfig,
} from "@/lib/maps/style";

function layer(overrides: Partial<MapLayer> = {}): MapLayer {
  return {
    id: "zones",
    name: "Zones",
    description: "",
    kind: "fill",
    source_type: "arcgis",
    visible: true,
    style: {
      color: "#3b82f6",
      opacity: 0.35,
      line_width: 2,
      circle_radius: 6,
      color_property: null,
      color_map: {},
    },
    legend: [],
    geojson_path: "/api/v1/plugins/maps/layers/zones/geojson",
    fetched_at: null,
    error: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("tile config", () => {
  it("defaults to OSM raster tiles with the OSM credit", () => {
    expect(resolveTileConfig()).toEqual({ tileUrl: OSM_TILE_URL, attribution: OSM_ATTRIBUTION });
    expect(OSM_ATTRIBUTION).toBe("© OpenStreetMap contributors");
  });

  it("takes a tile URL from the environment", () => {
    vi.stubEnv("NEXT_PUBLIC_MAPS_TILE_URL", "https://tiles.example.org/{z}/{x}/{y}.png");
    vi.stubEnv("NEXT_PUBLIC_MAPS_TILE_ATTRIBUTION", "© Example Tiles");
    expect(resolveTileConfig()).toEqual({
      tileUrl: "https://tiles.example.org/{z}/{x}/{y}.png",
      attribution: "© Example Tiles",
    });
  });

  it("lets props win over the environment", () => {
    vi.stubEnv("NEXT_PUBLIC_MAPS_TILE_URL", "https://tiles.example.org/{z}/{x}/{y}.png");
    const config = resolveTileConfig({ tileUrl: "https://mine.example/{z}/{x}/{y}.png" });
    expect(config.tileUrl).toBe("https://mine.example/{z}/{x}/{y}.png");
  });

  it("never drops the OSM credit from OSM-hosted tiles", () => {
    expect(resolveTileConfig({ attribution: "" }).attribution).toBe(OSM_ATTRIBUTION);
    expect(resolveTileConfig({ attribution: "Zones: County GIS" }).attribution).toBe(
      `${OSM_ATTRIBUTION} | Zones: County GIS`,
    );
    const other = resolveTileConfig({
      tileUrl: "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
    });
    expect(other.attribution).toBe(OSM_ATTRIBUTION);
    expect(resolveTileConfig({ tileUrl: "not a url", attribution: "x" }).attribution).toBe("x");
  });

  it("builds a raster base style carrying the attribution", () => {
    const style = buildBaseStyle(resolveTileConfig());
    expect(style.version).toBe(8);
    expect(style.sources.basemap).toMatchObject({
      type: "raster",
      tiles: [OSM_TILE_URL],
      tileSize: 256,
      attribution: OSM_ATTRIBUTION,
    });
    expect(style.layers).toEqual([{ id: "basemap", type: "raster", source: "basemap" }]);
  });
});

describe("layer styles", () => {
  it("uses a fixed colour unless the layer colours by property", () => {
    expect(colorExpression(layer().style)).toBe("#3b82f6");
    const byLevel = layer({
      style: { ...layer().style, color_property: "level", color_map: { "1": "#ff0", "3": "#f00" } },
    }).style;
    expect(colorExpression(byLevel)).toEqual([
      "match",
      ["to-string", ["get", "level"]],
      "1",
      "#ff0",
      "3",
      "#f00",
      "#3b82f6",
    ]);
  });

  it("draws polygons as a fill plus an outline", () => {
    const specs = layerSpecs(layer());
    expect(specs.map((s) => [s.id, s.type, s.source])).toEqual([
      ["maps-zones-fill", "fill", "maps-zones"],
      ["maps-zones-outline", "line", "maps-zones"],
    ]);
    expect(specs[0].paint["fill-opacity"]).toBe(0.35);
    expect(specs[0].layout.visibility).toBe("visible");
  });

  it("draws lines and points, hidden when asked", () => {
    const [line] = layerSpecs(layer({ kind: "line" }), false);
    expect(line.type).toBe("line");
    expect(line.layout.visibility).toBe("none");
    const [circle] = layerSpecs(layer({ kind: "circle", visible: false }));
    expect(circle.type).toBe("circle");
    expect(circle.paint["circle-radius"]).toBe(6);
    expect(circle.layout.visibility).toBe("none");
  });
});

describe("legend", () => {
  const zones = layer({
    legend: [
      { label: "Level 1", color: "#ff0", value: "1" },
      { label: "Level 3", color: "#f00", value: "3" },
    ],
  });
  const roads = layer({ id: "roads", name: "Roads", kind: "line", visible: false });

  it("lists switched-on layers, with a name row for layers without entries", () => {
    const visibility = initialVisibility([zones, roads]);
    expect(visibility).toEqual({ zones: true, roads: false });
    expect(legendSections([zones, roads], visibility).map((s) => s.layerId)).toEqual(["zones"]);
    const both = legendSections([zones, roads], { roads: true });
    expect(both[1].entries).toEqual([{ label: "Roads", color: "#3b82f6", value: null }]);
  });

  it("renders legend rows and layer toggles", () => {
    const legendHtml = renderToStaticMarkup(
      createElement(MapLegend, { sections: legendSections([zones], { zones: true }) }),
    );
    expect(legendHtml).toContain('aria-label="Map legend"');
    expect(legendHtml).toContain("Level 3");
    expect(legendHtml).toContain("background-color:#f00");
    expect(renderToStaticMarkup(createElement(MapLegend, { sections: [] }))).toBe("");

    const togglesHtml = renderToStaticMarkup(
      createElement(LayerToggles, {
        layers: [zones, { ...roads, error: "The feed answered HTTP 500." }],
        visibility: { zones: true },
        onToggle: () => {},
      }),
    );
    expect(togglesHtml.match(/type="checkbox"/g)).toHaveLength(2);
    expect(togglesHtml).toContain('name="layer-zones" checked=""');
    expect(togglesHtml).not.toContain('name="layer-roads" checked=""');
    expect(togglesHtml).toContain("may be out of date");
    expect(
      renderToStaticMarkup(
        createElement(LayerToggles, { layers: [], visibility: {}, onToggle: () => {} }),
      ),
    ).toBe("");
  });

  it("server-renders the map shell without loading maplibre", () => {
    const html = renderToStaticMarkup(createElement(MapView, { layers: [zones] }));
    expect(html).toContain('aria-label="Map"');
    expect(html).toContain(`data-tile-url="${OSM_TILE_URL}"`);
    expect(html).toContain("Zones");
    expect(html).toContain("Level 1");
    const bare = renderToStaticMarkup(
      createElement(MapView, { layers: [zones], showLegend: false, showToggles: false }),
    );
    expect(bare).not.toContain("Level 1");
  });
});

describe("maps API client", () => {
  it("builds the GeoJSON URL from the layer path", () => {
    expect(layerGeoJsonUrl(layer())).toMatch(/\/api\/v1\/plugins\/maps\/layers\/zones\/geojson$/);
  });

  it("calls the point and route checks", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response(JSON.stringify({ clear: true, buffer_m: 0, hits: [], matches: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await checkPoint(-117.4, 47.6, ["zones", "roads"]);
    const [pointUrl] = fetchMock.mock.calls[0] as unknown as [string];
    expect(pointUrl).toContain("/api/v1/plugins/maps/checks/point?lon=-117.4&lat=47.6");
    expect(pointUrl).toContain("layers=zones%2Croads");

    await checkPoint(0, 0);
    expect(fetchMock.mock.calls[1][0 as never]).not.toContain("layers=");

    await checkRoute([
      [0, 0],
      [1, 1],
    ], 250);
    const [routeUrl, init] = fetchMock.mock.calls[2] as unknown as [string, RequestInit];
    expect(routeUrl).toMatch(/\/api\/v1\/plugins\/maps\/checks\/route$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      coordinates: [
        [0, 0],
        [1, 1],
      ],
      buffer_m: 250,
      layers: null,
    });
  });
});
