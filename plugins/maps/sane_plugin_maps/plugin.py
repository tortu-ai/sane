# SPDX-License-Identifier: Apache-2.0
"""The maps plugin's entry point class, found by the Sane plugin host."""

from __future__ import annotations

from typing import ClassVar

from fastapi import APIRouter
from sane_core.jobs import Blueprint
from sane_core.plugins.base import BasePlugin
from sane_core.plugins.sockets.base import SocketBinding

from sane_plugin_maps.cache import default_cache
from sane_plugin_maps.jobs import build_job_blueprint
from sane_plugin_maps.router import router


class MapsPlugin(BasePlugin):
    """Opt-in: fills no socket. Routes mount at ``/api/v1/plugins/maps``."""

    id: ClassVar[str] = "maps"
    name: ClassVar[str] = "Maps"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = (
        "Map layers with a legend, cached GeoJSON and ArcGIS feeds, and "
        "point-in-zone and route checks."
    )
    fulfills: ClassVar[list[SocketBinding]] = []
    api_router: ClassVar[APIRouter | None] = router

    @classmethod
    def job_blueprint(cls) -> Blueprint | None:
        """The feed refresh timer, when ``MAPS_FEED_REFRESH_CRON`` is set."""
        return build_job_blueprint()

    async def initialize(self) -> None:
        """Nothing to set up; feeds are fetched lazily on first use."""

    async def shutdown(self) -> None:
        """Drop cached feeds on app teardown."""
        default_cache.clear()
