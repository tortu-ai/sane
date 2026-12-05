# SPDX-License-Identifier: Apache-2.0
"""Switching plugins on and off from settings, without a redeploy.

``SANE_PLUGINS_DISABLED`` turns a plugin off for good, from the deploy. A
switch turns it off from the admin pages and is kept in
``sane.plugin_switches``. Switching a plugin off:

* **stops it at once**: its routes answer 404 ``plugin_off``, its background
  tasks are skipped when they come up, and ``GET /api/v1/plugins`` reports it
  off so the screens hide its nav;
* **keeps its code loaded until the next restart**, because Python can't
  unload a module: after a restart the loader doesn't import it at all, so its
  code and its optional dependencies stay out of the process;
* **keeps its data**: nothing is deleted. Deleting a plugin's data is a
  separate step that asks first.

Switching it back on works at once when its code is still loaded; when it
wasn't loaded at boot, it needs a restart. :func:`restart_required` tells the
screens which case they are in.

Only plugins from outside sane-core can be switched: sane-core's built-ins
(sign-in among them) are shared code and stay on, short of
``SANE_PLUGINS_DISABLED``.

Each process keeps the off list in memory and reads it again from the
database when it is older than ``PLUGIN_SWITCH_REFRESH_SECONDS``, so a change
made in one web worker reaches the other workers and the job worker within
that time. The process that makes the change sees it at once.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.service import record_audit
from sane_core.auth.models import User
from sane_core.config import get_settings
from sane_core.errors import SaneError
from sane_core.plugins.models import PluginSwitch

logger = logging.getLogger(__name__)

_OFF_SQL = "SELECT plugin_id FROM sane.plugin_switches WHERE NOT is_on"

# The process's view of the off list: which ids, and when it was read
# (``time.monotonic()``; 0.0 = never read).
_CACHE: dict[str, object] = {"off": frozenset(), "read_at": 0.0}


class PluginOffError(SaneError):
    """A request reached a plugin that an admin switched off."""

    slug = "plugin_off"
    status = 404


class PluginNotSwitchableError(SaneError):
    """The plugin can't be switched from settings (a sane-core built-in, or unknown)."""

    slug = "plugin_not_switchable"
    status = 409


# ---------------------------------------------------------------------------
# Reading the off list
# ---------------------------------------------------------------------------


def read_off_ids_sync(database_url: str | None = None) -> frozenset[str]:
    """Read the switched-off plugin ids straight from the database.

    Synchronous on purpose: the loader runs while the app is being built,
    before any event loop, and the job worker's sync tasks run in threads.
    When the table can't be read (no database yet, the migration not run), it
    logs and answers "none off": the route gate reads again on the first
    request, so a plugin switched off is still stopped there.
    """
    import psycopg  # noqa: PLC0415 — only needed here; psycopg ships with sane-core

    from sane_core.jobs.conninfo import conninfo_from_database_url  # noqa: PLC0415

    url = database_url or get_settings().database_url
    try:
        conninfo = conninfo_from_database_url(url, schema=None)
        with psycopg.connect(conninfo, connect_timeout=5) as conn:
            rows = conn.execute(_OFF_SQL).fetchall()
    except Exception as exc:
        logger.info("plugin.switches.unreadable error=%s", type(exc).__name__)
        return frozenset()
    return frozenset(str(row[0]) for row in rows)


def _refresh_seconds() -> float:
    return float(get_settings().plugin_switch_refresh_seconds)


def _store(off: frozenset[str]) -> frozenset[str]:
    _CACHE["off"] = off
    _CACHE["read_at"] = time.monotonic()
    return off


def _stale() -> bool:
    read_at = float(_CACHE["read_at"])  # type: ignore[arg-type]
    return read_at == 0.0 or time.monotonic() - read_at >= _refresh_seconds()


def off_ids_sync() -> frozenset[str]:
    """The off list, read again when stale (for sync code: the worker's sync tasks)."""
    if _stale():
        return _store(read_off_ids_sync())
    return _CACHE["off"]  # type: ignore[return-value]


async def off_ids() -> frozenset[str]:
    """The off list, read again in a thread when stale."""
    if _stale():
        return _store(await asyncio.to_thread(read_off_ids_sync))
    return _CACHE["off"]  # type: ignore[return-value]


async def is_switched_off(plugin_id: str) -> bool:
    """True when an admin has switched ``plugin_id`` off."""
    return plugin_id in await off_ids()


def remember_boot_read(off: frozenset[str]) -> None:
    """Keep the loader's boot-time read, so the first request doesn't read again."""
    _store(off)


# ---------------------------------------------------------------------------
# Changing a switch
# ---------------------------------------------------------------------------


async def switch_states(db: AsyncSession) -> dict[str, PluginSwitch]:
    """Every switch row, by plugin id (a plugin with no row is on)."""
    rows = (await db.execute(select(PluginSwitch))).scalars().all()
    return {row.plugin_id: row for row in rows}


async def set_switch(db: AsyncSession, plugin_id: str, *, on: bool, actor: User) -> PluginSwitch:
    """Switch ``plugin_id`` on or off, write an audit row, and update this process.

    The caller checks the plugin may be switched (:func:`is_switchable`).
    Switching to the state it is already in changes nothing and writes no
    audit row.
    """
    row = await db.get(PluginSwitch, plugin_id)
    was_on = True if row is None else row.is_on
    if row is None:
        row = PluginSwitch(plugin_id=plugin_id, is_on=on, changed_by=actor.id)
        db.add(row)
    elif row.is_on == on:
        return row
    else:
        row.is_on = on
        row.changed_at = datetime.now(UTC)
        row.changed_by = actor.id
    await db.flush()
    if was_on != on:
        await record_audit(
            db,
            action="plugin.switched_on" if on else "plugin.switched_off",
            actor=actor,
            target_kind="plugin",
            target_id=plugin_id,
        )
    off = set(_CACHE["off"])  # type: ignore[arg-type]
    if on:
        off.discard(plugin_id)
    else:
        off.add(plugin_id)
    _store(frozenset(off))
    logger.info("plugin.switched id=%s on=%s", plugin_id, on)
    return row


def reset_for_testing() -> None:
    """Forget the cached off list."""
    _CACHE["off"] = frozenset()
    _CACHE["read_at"] = 0.0
