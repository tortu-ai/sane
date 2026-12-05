# SPDX-License-Identifier: Apache-2.0
"""Admin routes for plugin switches and restarting, under ``/api/v1/admin``.

| Route | Does |
|---|---|
| ``GET /plugins`` | every discovered plugin with its switch and whether a restart is due |
| ``PUT /plugins/{id}`` | switch a plugin on or off (``{"on": false}``) |
| ``POST /restart`` | restart this server process (only with ``ADMIN_RESTART_ENABLED``) |

All need a Sane super admin. What a switch does is in
:mod:`sane_core.plugins.switches`: off stops the plugin's routes, tasks and
nav at once, keeps its data, and keeps its code loaded until a restart.

``POST /restart`` ends this process gracefully a moment after it answers, so
it only brings the app back when something restarts the process: Docker's
``restart: unless-stopped`` (the Sane compose files) or a process manager.
That is why it is off unless ``ADMIN_RESTART_ENABLED`` is true. It restarts
the web process it reaches; the job worker skips a switched-off plugin's
tasks until it is restarted by the next deploy.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from datetime import datetime

from fastapi import APIRouter, status
from pydantic import BaseModel

from sane_core.access.deps import SaneAdmin
from sane_core.audit.service import record_audit
from sane_core.config import get_settings
from sane_core.deps import DbSession
from sane_core.errors import NotFoundError, SaneError
from sane_core.plugins import loader, switches
from sane_core.plugins.loader import PluginStatus
from sane_core.plugins.models import PluginSwitch

logger = logging.getLogger(__name__)

router = APIRouter()

#: Seconds between answering ``POST /restart`` and signalling the process.
RESTART_DELAY_SECONDS = 0.5


class AdminPluginOut(BaseModel):
    """One plugin as the admin plugins page shows it."""

    id: str
    name: str
    version: str
    description: str
    distribution: str
    #: What happened at boot: loaded, failed, skipped or incompatible.
    state: str
    reason: str | None
    #: False for sane-core's built-ins, and for plugins the deploy turned off or didn't pin.
    switchable: bool
    #: The switch: whether the plugin should run.
    on: bool
    #: Whether this process imported the plugin's code at boot.
    code_loaded: bool
    #: The switch and the loaded code disagree until a restart.
    restart_required: bool
    changed_at: datetime | None
    changed_by: str | None


class AdminPluginsOut(BaseModel):
    items: list[AdminPluginOut]
    #: Whether ``POST /restart`` is available on this install.
    restart_enabled: bool


class PluginSwitchIn(BaseModel):
    on: bool


class RestartOut(BaseModel):
    restarting: bool


class RestartDisabledError(SaneError):
    """Restarting from the admin pages is off for this install."""

    slug = "restart_disabled"
    status = 409


def _row(status_: PluginStatus, switch: PluginSwitch | None) -> AdminPluginOut:
    manifest = status_.manifest
    can_switch = loader.switchable(status_)
    on = True if switch is None or not can_switch else switch.is_on
    return AdminPluginOut(
        id=status_.plugin_id,
        name=manifest.name if manifest else status_.plugin_id,
        version=manifest.version if manifest else status_.distribution_version,
        description=manifest.description if manifest else "",
        distribution=status_.distribution,
        state=status_.state.value,
        reason=status_.reason,
        switchable=can_switch,
        on=on,
        code_loaded=loader.code_loaded(status_),
        restart_required=loader.restart_required(status_, off=not on),
        changed_at=switch.changed_at if switch else None,
        changed_by=switch.changed_by if switch else None,
    )


@router.get("/plugins", response_model=AdminPluginsOut)
async def list_plugin_switches(_admin: SaneAdmin, db: DbSession) -> AdminPluginsOut:
    """Every discovered plugin, its switch, and whether a restart is due."""
    rows = await switches.switch_states(db)
    return AdminPluginsOut(
        items=[_row(s, rows.get(s.plugin_id)) for s in loader.all_statuses()],
        restart_enabled=get_settings().admin_restart_enabled,
    )


@router.put("/plugins/{plugin_id}", response_model=AdminPluginOut)
async def switch_plugin(
    plugin_id: str, body: PluginSwitchIn, admin: SaneAdmin, db: DbSession
) -> AdminPluginOut:
    """Switch a plugin on or off. Its data is kept either way.

    404 for a plugin this install doesn't have; 409 ``plugin_not_switchable``
    for sane-core's built-ins and for plugins the deploy turned off or didn't
    pin.
    """
    found = loader.get_status(plugin_id)
    if found is None:
        raise NotFoundError(f"No plugin '{plugin_id}' on this install.")
    if not loader.switchable(found):
        raise switches.PluginNotSwitchableError(
            f"The plugin '{plugin_id}' can't be switched from settings."
        )
    switch = await switches.set_switch(db, plugin_id, on=body.on, actor=admin)
    return _row(found, switch)


def _signal_self() -> None:
    logger.warning("sane.restart pid=%s", os.getpid())
    os.kill(os.getpid(), signal.SIGTERM)


@router.post("/restart", response_model=RestartOut, status_code=status.HTTP_202_ACCEPTED)
async def restart(admin: SaneAdmin, db: DbSession) -> RestartOut:
    """Restart this server process, so switched plugins load or unload.

    Answers 202 first, then ends the process gracefully; Docker's restart
    policy starts it again. 409 ``restart_disabled`` unless
    ``ADMIN_RESTART_ENABLED`` is true.
    """
    if not get_settings().admin_restart_enabled:
        raise RestartDisabledError("Restarting from the admin pages is off for this install.")
    await record_audit(db, action="sane.restart_requested", actor=admin)
    asyncio.get_running_loop().call_later(RESTART_DELAY_SECONDS, _signal_self)
    return RestartOut(restarting=True)
