# SPDX-License-Identifier: Apache-2.0
"""The costs plugin's entry point class, found by the Sane plugin host."""

from __future__ import annotations

from typing import ClassVar

from fastapi import APIRouter
from sane_core.plugins.base import BasePlugin
from sane_core.plugins.sockets.base import SocketBinding

from sane_plugin_costs.declaration import load_declared_costs
from sane_plugin_costs.router import router


class CostsPlugin(BasePlugin):
    """Opt-in: fills no socket. Routes mount at ``/api/v1/plugins/costs``."""

    id: ClassVar[str] = "costs"
    name: ClassVar[str] = "Costs"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = (
        "The app's declared fixed costs and monthly totals, read with a service key."
    )
    fulfills: ClassVar[list[SocketBinding]] = []
    api_router: ClassVar[APIRouter | None] = router

    async def initialize(self) -> None:
        """Nothing to set up; the declaration is read when the plugin loads."""


# The plugin host imports this module while it loads the plugin, so the
# declaration is read and checked at startup: a bad one fails the plugin's
# load (state "failed" with the reason) and its routes are never mounted.
load_declared_costs()
