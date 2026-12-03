# SPDX-License-Identifier: Apache-2.0
"""Maps plugin settings, read from ``MAPS_*`` environment variables."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

#: OpenStreetMap's public raster tiles. Fine for development and light use;
#: OSM's tile usage policy rules out heavy production traffic, so a busy app
#: should point ``MAPS_TILE_URL`` at its own or a paid tile server.
OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_ATTRIBUTION = "© OpenStreetMap contributors"


class MapsSettings(BaseSettings):
    """Runtime configuration for the maps plugin."""

    model_config = SettingsConfigDict(env_prefix="MAPS_", extra="ignore")

    tile_url: str = Field(default=OSM_TILE_URL)
    tile_attribution: str = Field(default=OSM_ATTRIBUTION)
    # A feed is fetched at most once per this many seconds (per layer; a
    # layer's own refresh_seconds wins).
    feed_refresh_seconds: int = Field(default=300, ge=1)
    # Refresh every feed on this cron schedule in Sane's job worker
    # (``*/5 * * * *``; a sixth field adds seconds). Empty: no timer.
    feed_refresh_cron: str = Field(default="")
    # After a failed fetch, wait this long (or the refresh interval, if
    # shorter) before trying again.
    feed_retry_seconds: int = Field(default=60, ge=1)
    feed_timeout_seconds: float = Field(default=10.0, gt=0)
    # Largest feed body accepted, summed over every page of a paged feed.
    feed_max_bytes: int = Field(default=20_000_000, ge=1)
    # Most pages read from one ArcGIS layer query.
    arcgis_max_pages: int = Field(default=50, ge=1)


@lru_cache
def get_maps_settings() -> MapsSettings:
    """Return the cached settings instance (tests call ``cache_clear``)."""
    return MapsSettings()
