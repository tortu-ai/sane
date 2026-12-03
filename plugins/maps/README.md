# maps

**Socket**: none (opt-in)
**Package**: `sane-plugin-maps` 0.1.0, entry point `maps`
**Licence**: Apache-2.0

An opt-in map plugin for Sane apps. It gives an app:

- **Layers**: each with an id, a name, a kind (`fill` for polygons, `line`,
  `circle` for points), a source, style hints and legend entries.
- **Feeds**: a GeoJSON URL, or an ArcGIS FeatureServer/MapServer layer read
  through its query API (as GeoJSON, paging until the server says there is no
  more). Apps can also hand over features directly (`InlineSource`).
- **A cache**: each feed is fetched at most once per interval, through one
  async function, `refresh(layer)`. Reads fetch lazily when data is missing or
  stale.
- **A refresh timer** (optional): with `MAPS_FEED_REFRESH_CRON` set, Sane's
  job worker runs `maps:refresh_feeds` on that schedule (see
  [Refresh on a timer](#refresh-on-a-timer)).
- **Checks** on shapely: which features contain a point, and whether a route
  crosses or comes within a distance of any feature.
- **Read-only HTTP routes** under `/api/v1/plugins/maps`.
- **A React map** (`<MapView>`) on MapLibre GL with OpenStreetMap raster
  tiles, layer toggles and a legend.

The plugin ships no layers of its own. Apps and app-specific plugins (for
example a wildfire plugin for Bugout) register theirs on top.

## Turn it on

1. Add the package to the app's backend dependencies (in this monorepo it is
   the `plugins/maps` workspace member).
2. Pin it in the app's `pyproject.toml`. The plugin host loads only pinned
   plugins:

   ```toml
   [tool.sane.plugins]
   "sane-plugin-maps" = "0.1.0"
   ```

3. Register layers at startup (see below) and render `<MapView>` on a page.

`SANE_PLUGINS_DISABLED=maps` switches it off again without unpinning.

## Config keys

Backend (environment):

- `MAPS_TILE_URL`
- `MAPS_TILE_ATTRIBUTION`
- `MAPS_FEED_REFRESH_SECONDS`
- `MAPS_FEED_REFRESH_CRON` (empty by default: no timer)
- `MAPS_FEED_RETRY_SECONDS`
- `MAPS_FEED_TIMEOUT_SECONDS`
- `MAPS_FEED_MAX_BYTES`
- `MAPS_ARCGIS_MAX_PAGES`
- `REGISTRY_ALLOW_PRIVATE_URLS` (sane-core's setting; turns the private-address
  check off for local development only)

Frontend (build time):

- `NEXT_PUBLIC_MAPS_TILE_URL`
- `NEXT_PUBLIC_MAPS_TILE_ATTRIBUTION`

### About the default tiles

The default tile URL is OpenStreetMap's public tile server. It is fine for
development and light use, but OSM's tile usage policy does not allow heavy
production traffic. A busy app should point `MAPS_TILE_URL` /
`NEXT_PUBLIC_MAPS_TILE_URL` at its own tile server or a paid provider. While
the tiles come from openstreetmap.org, the map always shows
"© OpenStreetMap contributors", which OSM's licence requires.

## Add your own layers

```python
from sane_plugin_maps import (
    ArcGISSource,
    LayerDefinition,
    LayerKind,
    LegendEntry,
    StyleHints,
    register_layer,
)

register_layer(
    LayerDefinition(
        id="zones",
        name="Zones",
        kind=LayerKind.FILL,
        source=ArcGISSource(
            "https://gis.example.org/arcgis/rest/services/Zones/FeatureServer/0",
            where="STATUS <> 'Closed'",
        ),
        style=StyleHints(color_property="LEVEL", color_map={"1": "#facc15", "2": "#f97316"}),
        legend=[LegendEntry("Level 1", "#facc15", "1"), LegendEntry("Level 2", "#f97316", "2")],
        refresh_seconds=120,
    )
)
```

Call `register_layer` once at startup, for example from your own plugin's
module or your app's startup code. Layer ids are lowercase letters, digits,
`-` and `_`; registering the same id twice is an error.

To keep feeds warm, or to force a fetch after an alert:

```python
from sane_plugin_maps import refresh

await refresh("zones")  # fetches only if the interval has passed
await refresh("zones", force=True)  # fetches now
```

Your own server code can run the checks without HTTP:

```python
from sane_plugin_maps import FeatureIndex, get_layer_data, point_in_zones

entry = await get_layer_data("zones")
matches = point_in_zones(FeatureIndex(entry.data), lon=-117.43, lat=47.66)
```

## Routes

All under `/api/v1/plugins/maps`, all need a signed-in user, none change
anything:

| Method | Path | Returns |
|---|---|---|
| GET | `/config` | tile URL and attribution |
| GET | `/layers` | layers (feed URLs are not exposed) with last fetch time and error |
| GET | `/legend` | legend entries per layer |
| GET | `/layers/{id}/geojson` | the cached FeatureCollection |
| GET | `/checks/point?lon=&lat=&layers=` | features containing the point |
| POST | `/checks/route` | `{coordinates: [[lon, lat], ...], buffer_m, layers}`: hits, nearest first |

The route check is a POST only because a route can be too long for a query
string. Errors use Sane's `{error, message, hint?, trace_id}` envelope; a feed
that has never been fetched successfully answers 502 `feed_unavailable`. When
a later fetch fails, the last good data keeps being served with an
`X-Maps-Stale: 1` header.

## Fetch safety

Feed URLs are checked with sane-core's outbound URL guard
(`sane_core.net.check_outbound_url`) right before every request: http(s)
only, no credentials in the URL, and no private, loopback or link-local
addresses. Redirects are not followed, every request has a timeout, and the
body is read as a stream that stops at `MAPS_FEED_MAX_BYTES` (summed over all
pages of a paged feed).

## Frontend

`<MapView>` lives in sane-core's frontend at `components/maps/Map_View.tsx`
(with `Layer_Toggles.tsx` and `Map_Legend.tsx`), its API client at
`lib/api/maps.ts` and its pure style helpers at `lib/maps/style.ts`. They move
to the shared UI package, `@tortu-ai/sane-ui`, once that package exists.

```tsx
const layers = await listMapLayers();
<MapView layers={layers} center={[-117.43, 47.66]} zoom={10}
         onMapClick={({ lon, lat }) => checkPoint(lon, lat)} />
```

## Refresh on a timer

Set `MAPS_FEED_REFRESH_CRON` to a cron expression (`*/5 * * * *` is every
five minutes; a sixth field adds seconds) and run Sane's job worker
(`python -m sane_core.cli jobs worker`, see sane-core's `docs/JOBS.md`). The
plugin then registers one periodic task, `maps:refresh_feeds`, which fetches
every registered layer's feed on that schedule, whether or not it is stale.
A bad expression stops the worker at startup. Unset, nothing is registered.

The worker needs the app's layers: list the module that registers them in
`JOBS_MODULES`, or the task finds no layers to refresh.

The feed cache lives in process memory, so today the timer keeps the
**worker's** copy warm, not the web process's: reads in the web process
still fetch on their own when their copy is stale. The timer pays off once
the cache is shared between processes (or the worker runs inside the web
process), which this version does not do.

## Limits in this version

- The cache is in process memory: each process keeps its own copy, and a
  restart starts empty. The refresh timer warms only the job worker's copy.
- Layers are app-wide, not per group.
- Distances are measured on a flat projection centred on the route: accurate
  for routes of tens of kilometres, not for continent-wide lines.

## Tests

```bash
cd plugins/maps
uv sync
uv run pytest --cov=sane_plugin_maps
```

Tests use `httpx.MockTransport`; nothing touches the network.
