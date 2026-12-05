# SPDX-License-Identifier: Apache-2.0
"""Turning installed plugins off and on from settings, without a redeploy.

An admin switches a plugin off on the admin screen
(``PUT /api/v1/admin/plugins/{id}``). From then on:

* **at once**, in every process: the plugin's API routes answer 404
  ``plugin_off``, its background jobs do nothing when they come due, and
  ``GET /api/v1/plugins`` reports it off, so the screens hide its pages;
* **after a restart**, its code isn't imported at all: the loader skips it
  (status ``skipped``, reason ``switched_off``), so neither the plugin nor
  the libraries only it uses are loaded;
* its **data is kept**: no table is touched. Deleting a plugin's data is a
  separate step.

Switching it back on works at once for a plugin whose code is still loaded,
and after a restart for one that was skipped at boot.

"At once" means within :data:`CACHE_SECONDS`: each process keeps the list of
switched-off plugins for that long, so a busy route doesn't read the
database on every request. The process that saves a change forgets its copy
straight away.

Plugins built into sane-core (oauth-connect, which carries sign-in, and the
Design Agent) can't be switched here: turning sign-in off from a screen could
lock every admin out. ``SANE_PLUGINS_DISABLED`` still turns them off at boot.
"""

from __future__ import annotations

import functools
import inspect
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.plugins.models import PluginSwitch

logger = logging.getLogger(__name__)

#: How long a process trusts its copy of the switched-off list, in seconds.
CACHE_SECONDS = 2.0

_SELECT_OFF_STMT = text("SELECT plugin_id FROM sane.plugin_switches WHERE enabled IS false")
_SELECT_OFF = _SELECT_OFF_STMT.text  # the same SQL, for the sync driver at boot

# The process's copy: when it was read (monotonic seconds) and what it said.
_CACHE: dict[str, Any] = {"at": None, "off": frozenset()}


class PluginOffError(Exception):
    """A switched-off plugin was asked to do something."""


def forget_cache() -> None:
    """Drop this process's copy, so the next check reads the database."""
    _CACHE["at"] = None


def _fresh() -> bool:
    at = _CACHE["at"]
    return at is not None and time.monotonic() - at < CACHE_SECONDS


def _store(off: frozenset[str]) -> frozenset[str]:
    _CACHE["at"] = time.monotonic()
    _CACHE["off"] = off
    return off


async def switched_off_ids(db: AsyncSession | None = None) -> frozenset[str]:
    """The ids of every plugin an admin has switched off.

    Reads the database at most once every :data:`CACHE_SECONDS` per process.
    When the database can't be read (the table isn't there yet before the
    migration, or Postgres is down), the last answer stands and a warning is
    logged: a read error never turns a plugin on or off by itself.
    """
    if _fresh():
        return _CACHE["off"]
    try:
        if db is not None:
            rows = (await db.execute(_SELECT_OFF_STMT)).scalars().all()
        else:
            from sane_core.database import get_engine  # noqa: PLC0415 — engine is built lazily

            async with get_engine().connect() as conn:
                rows = (await conn.execute(_SELECT_OFF_STMT)).scalars().all()
    except Exception as exc:  # a read error keeps the last answer
        logger.warning("plugin.switches_unreadable reason=%s", type(exc).__name__)
        return _CACHE["off"]
    return _store(frozenset(rows))


def switched_off_ids_sync(database_url: str) -> frozenset[str]:
    """:func:`switched_off_ids` for code that can't await (boot, sync jobs).

    Opens one short psycopg connection (the driver the job queue uses).
    Answers the empty set, with a warning, when the database can't be read.
    """
    if _fresh():
        return _CACHE["off"]
    try:
        import psycopg  # noqa: PLC0415 — only needed here

        from sane_core.jobs.conninfo import conninfo_from_database_url  # noqa: PLC0415

        conninfo = conninfo_from_database_url(database_url)
        with psycopg.connect(conninfo, connect_timeout=5) as conn:
            rows = [row[0] for row in conn.execute(_SELECT_OFF).fetchall()]
    except Exception as exc:  # a read error keeps the last answer
        logger.warning("plugin.switches_unreadable reason=%s", type(exc).__name__)
        return _CACHE["off"]
    return _store(frozenset(rows))


async def is_on(plugin_id: str) -> bool:
    """Whether ``plugin_id`` is on (not switched off in settings)."""
    return plugin_id not in await switched_off_ids()


async def set_switch(
    db: AsyncSession, *, plugin_id: str, enabled: bool, changed_by_id: str | None
) -> PluginSwitch:
    """Save one plugin's switch and forget this process's copy.

    The caller commits (the request's session does) and records the audit
    event; the admin route does both.
    """
    row = (
        await db.execute(select(PluginSwitch).where(PluginSwitch.plugin_id == plugin_id))
    ).scalar_one_or_none()
    if row is None:
        row = PluginSwitch(plugin_id=plugin_id, enabled=enabled, changed_by_id=changed_by_id)
        db.add(row)
    else:
        row.enabled = enabled
        row.changed_by_id = changed_by_id
        row.changed_at = datetime.now(UTC)
    await db.flush()
    forget_cache()
    return row


def guard_task(plugin_id: str, func: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a plugin's job function so it does nothing while the plugin is off.

    The job still comes due (procrastinate keeps its schedule) and finishes
    at once with ``None``, logged as ``plugin.job_skipped``; nothing is lost
    and nothing piles up. Async functions stay async, so the worker runs
    them the same way.
    """
    if getattr(func, "__sane_plugin_guard__", None) == plugin_id:
        return func

    if inspect.iscoroutinefunction(func):

        @functools.wraps(func)
        async def guarded_async(*args: Any, **kwargs: Any) -> Any:
            if not await is_on(plugin_id):
                logger.info("plugin.job_skipped id=%s reason=switched_off", plugin_id)
                return None
            return await func(*args, **kwargs)

        guarded_async.__sane_plugin_guard__ = plugin_id  # type: ignore[attr-defined]
        return guarded_async

    @functools.wraps(func)
    def guarded_sync(*args: Any, **kwargs: Any) -> Any:
        from sane_core.config import get_settings  # noqa: PLC0415

        if plugin_id in switched_off_ids_sync(get_settings().database_url):
            logger.info("plugin.job_skipped id=%s reason=switched_off", plugin_id)
            return None
        return func(*args, **kwargs)

    guarded_sync.__sane_plugin_guard__ = plugin_id  # type: ignore[attr-defined]
    return guarded_sync


def reset_for_testing(off: frozenset[str] | None = None) -> None:
    """Forget the cache, or (with ``off``) pin it to a fixed answer for a test."""
    if off is None:
        forget_cache()
        _CACHE["off"] = frozenset()
    else:
        _store(off)
        _CACHE["at"] = float("inf")
