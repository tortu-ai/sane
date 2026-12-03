# SPDX-License-Identifier: Apache-2.0
"""Demo seeders: how an app or plugin adds its own fake rows to the demo.

Seeders come from two places, as job blueprints do (``sane_core.jobs``):

* **apps** call :func:`register_demo_seeder` at import time, from a module
  listed in ``JOBS_MODULES`` (the job worker, which runs the reset, imports
  those modules; so does the ``demo`` CLI);
* **plugins** return one from :meth:`BasePlugin.demo_seeder`; every loaded
  plugin's seeder is used under the plugin's id.

A seeder's ``seed`` runs after Sane's own demo users and group exist, in
registration order, with a :class:`DemoContext`. Its optional ``wipe`` runs
first on a reset, with the :class:`DemoScope` about to be deleted, so it can
remove rows Sane can't delete on its own (see :func:`sane_core.demo.wipe_demo`).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.plugins import loader as plugin_loader
from sane_core.plugins import registry as plugin_registry
from sane_core.tenancy.models import Tenant


class DemoConfigError(ValueError):
    """A demo seeder was registered wrongly."""


@dataclass(frozen=True)
class DemoContext:
    """What a seeder gets: the demo group, its users and the run's seed.

    ``users[0]`` is the sign-in user and the group's admin; the rest are
    members. Seed fake values from ``seed`` (``MyFactory.seed_random(ctx.seed)``
    for a polyfactory factory) so every run makes the same rows.
    """

    group: Tenant
    users: tuple[User, ...]
    seed: int

    @property
    def owner(self) -> User:
        """The sign-in user, admin of the demo group."""
        return self.users[0]


@dataclass(frozen=True)
class DemoScope:
    """The demo users and groups a reset is about to delete."""

    user_ids: frozenset[str]
    group_ids: frozenset[str]


SeedFn = Callable[[AsyncSession, DemoContext], Awaitable[None]]
WipeFn = Callable[[AsyncSession, DemoScope], Awaitable[None]]


@dataclass(frozen=True)
class DemoSeeder:
    """An app's or plugin's demo rows: ``seed`` makes them, ``wipe`` (optional) clears them."""

    seed: SeedFn
    wipe: WipeFn | None = None


# Seeders apps registered, by namespace, in registration order.
_REGISTERED: dict[str, DemoSeeder] = {}


def register_demo_seeder(namespace: str, seed: SeedFn, *, wipe: WipeFn | None = None) -> DemoSeeder:
    """Register an app's demo seeder under ``namespace`` (the app's name).

    Call it at import time from a module listed in ``JOBS_MODULES``. A
    namespace registers once; registering the same functions again is a no-op.
    """
    if not namespace or not namespace.strip():
        msg = "A demo seeder needs a non-empty namespace."
        raise DemoConfigError(msg)
    seeder = DemoSeeder(seed=seed, wipe=wipe)
    current = _REGISTERED.get(namespace)
    if current is not None and current != seeder:
        msg = f"The demo seeder namespace {namespace!r} is already registered."
        raise DemoConfigError(msg)
    _REGISTERED[namespace] = seeder
    return seeder


def registered_seeders() -> dict[str, DemoSeeder]:
    """The seeders apps registered, by namespace."""
    return dict(_REGISTERED)


def plugin_seeders() -> dict[str, DemoSeeder]:
    """Each loaded plugin's demo seeder, by plugin id (plugins without one are skipped)."""
    found: dict[str, DemoSeeder] = {}
    usable = (plugin_loader.PluginState.LOADED, plugin_loader.PluginState.INCOMPATIBLE)
    for status in plugin_loader.all_statuses():
        if status.state not in usable:
            continue
        plugin_cls = plugin_registry.get(status.plugin_id)
        if plugin_cls is None:
            continue
        seeder = plugin_cls.demo_seeder()
        if seeder is not None:
            found[plugin_cls.id] = seeder
    return found


def all_seeders() -> dict[str, DemoSeeder]:
    """Apps' seeders, then loaded plugins', in the order the seed runs them."""
    registered, plugins = registered_seeders(), plugin_seeders()
    clash = sorted(set(registered) & set(plugins))
    if clash:
        msg = f"Demo seeder namespaces {clash} are registered by an app and a plugin."
        raise DemoConfigError(msg)
    return {**registered, **plugins}


def reset_demo_seeders_for_testing() -> None:
    """Forget every registered seeder."""
    _REGISTERED.clear()
