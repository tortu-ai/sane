# SPDX-License-Identifier: Apache-2.0
"""Admin routes for plugin switches, mounted at ``/api/v1/admin/plugins``.

| Route | Does |
|---|---|
| ``GET /admin/plugins`` | every discovered plugin with its switch |
| ``PUT /admin/plugins/{id}`` | switch one plugin on or off (``{"on": false}``) |

Both need a Sane super admin with two-step sign-in
(:data:`sane_core.access.deps.SaneAdmin`). A change is written to the audit
log as ``plugin.switched_on`` or ``plugin.switched_off``. What a switch does
is in :mod:`sane_core.plugins.switches`; the screens show two notices from
the answer: ``switch.restart_needed`` ("the code stays loaded until a
restart" or "turns on after a restart") and that the plugin's data is kept.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from sane_core.access.deps import SaneAdmin
from sane_core.audit.service import record_audit
from sane_core.deps import DbSession
from sane_core.plugins import loader, switches
from sane_core.plugins.router import switch_view
from sane_core.plugins.schemas import PluginSwitchPublic

router = APIRouter()


class PluginSwitchRow(BaseModel):
    """One plugin, as the admin screen lists it."""

    id: str
    name: str
    version: str
    description: str
    distribution: str
    state: str
    reason: str | None = None
    switch: PluginSwitchPublic


class PluginSwitchUpdate(BaseModel):
    """``PUT /admin/plugins/{id}`` body."""

    on: bool


def _row(status_: loader.PluginStatus, off_ids: frozenset[str]) -> PluginSwitchRow:
    manifest = status_.manifest
    return PluginSwitchRow(
        id=status_.plugin_id,
        name=manifest.name if manifest else status_.plugin_id,
        version=manifest.version if manifest else status_.distribution_version,
        description=manifest.description if manifest else "",
        distribution=status_.distribution,
        state=status_.state.value,
        reason=status_.reason,
        switch=switch_view(status_, off_ids),
    )


@router.get(
    "",
    response_model=list[PluginSwitchRow],
    summary="List discovered plugins with their on/off switch",
)
async def list_switches(_admin: SaneAdmin, db: DbSession) -> list[PluginSwitchRow]:
    off_ids = await switches.switched_off_ids(db)
    return [_row(s, off_ids) for s in loader.all_statuses()]


@router.put(
    "/{plugin_id}",
    response_model=PluginSwitchRow,
    summary="Switch one plugin on or off",
)
async def put_switch(
    plugin_id: str, body: PluginSwitchUpdate, admin: SaneAdmin, db: DbSession
) -> PluginSwitchRow:
    found = loader.get_status(plugin_id)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown plugin")
    if found.distribution == loader.CORE_DISTRIBUTION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "built_in: this plugin is part of sane-core and can't be switched in "
                "settings; use SANE_PLUGINS_DISABLED"
            ),
        )
    await switches.set_switch(db, plugin_id=plugin_id, enabled=body.on, changed_by_id=admin.id)
    await record_audit(
        db,
        action="plugin.switched_on" if body.on else "plugin.switched_off",
        actor=admin,
        target_kind="plugin",
        target_id=plugin_id,
    )
    off_ids = await switches.switched_off_ids(db)
    return _row(found, off_ids)
