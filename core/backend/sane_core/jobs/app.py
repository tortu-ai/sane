# SPDX-License-Identifier: Apache-2.0
"""Sane's procrastinate App: one per process, built from Sane's settings.

Tasks come from these places, each a procrastinate :class:`Blueprint` added
under a namespace (task names become ``<namespace>:<task>``):

* **core** builds its own under the reserved ``sane`` namespace
  (:func:`core_blueprints`), from settings: the demo reset when ``DEMO`` is on.
* **apps** call :func:`register_jobs` at import time. The worker
  imports the modules listed in ``JOBS_MODULES`` first, so an app's tasks are
  known there too.
* **plugins** return a blueprint from :meth:`BasePlugin.job_blueprint`; every
  loaded plugin's blueprint is added under the plugin's id. While an admin
  has the plugin switched off (:mod:`sane_core.plugins.switches`), its tasks
  are skipped when they come up: the job finishes without running them.

Periodic tasks are tasks with ``@blueprint.periodic(cron=...)`` on top; the
worker defers them on schedule.
"""

from __future__ import annotations

import importlib
import inspect
import logging
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

from procrastinate import App, Blueprint, PsycopgConnector

from sane_core.config import Settings, get_settings
from sane_core.jobs.conninfo import JobsConfigError, conninfo_from_database_url
from sane_core.plugins import loader as plugin_loader
from sane_core.plugins import registry as plugin_registry
from sane_core.plugins import switches as plugin_switches

logger = logging.getLogger(__name__)

#: Core's own job namespace; apps and plugins can't take it.
CORE_NAMESPACE = "sane"

# Blueprints registered by apps, by namespace, in registration order.
_REGISTERED: dict[str, Blueprint] = {}
_APP: dict[str, App] = {}


def register_jobs(namespace: str, blueprint: Blueprint) -> Blueprint:
    """Register ``blueprint``'s tasks under ``namespace`` (the app's name).

    Call it at import time from a module listed in ``JOBS_MODULES``. A
    namespace can be registered once; plugin ids are taken by their plugins.
    """
    if not namespace or ":" in namespace:
        msg = f"A jobs namespace must be a non-empty name without ':' (got {namespace!r})."
        raise JobsConfigError(msg)
    if namespace == CORE_NAMESPACE:
        msg = f"The jobs namespace {CORE_NAMESPACE!r} is Sane's own; pick the app's name."
        raise JobsConfigError(msg)
    current = _REGISTERED.get(namespace)
    if current is blueprint:
        return blueprint
    if current is not None:
        msg = f"The jobs namespace {namespace!r} is already registered."
        raise JobsConfigError(msg)
    _REGISTERED[namespace] = blueprint
    return blueprint


def registered_blueprints() -> dict[str, Blueprint]:
    """The blueprints apps registered, by namespace."""
    return dict(_REGISTERED)


def plugin_blueprints() -> dict[str, Blueprint]:
    """Each loaded plugin's job blueprint, by plugin id (plugins without one are skipped).

    Reads the plugin host as it stands: the web app loads plugins when it is
    built; the worker loads them before it builds the job app.
    """
    found: dict[str, Blueprint] = {}
    usable = (plugin_loader.PluginState.LOADED, plugin_loader.PluginState.INCOMPATIBLE)
    for status in plugin_loader.all_statuses():
        if status.state not in usable:
            continue
        plugin_cls = plugin_registry.get(status.plugin_id)
        if plugin_cls is None:
            continue
        blueprint = plugin_cls.job_blueprint()
        if blueprint is not None:
            found[plugin_cls.id] = blueprint
    return found


def _switch_gates(plugin_id: str) -> tuple[Callable[..., Any], Callable[..., Awaitable[Any]]]:
    """A sync and an async task middleware that skip ``plugin_id``'s tasks while it is off."""

    def sync_gate(call_next: Callable[[], Any], context: Any, worker: Any) -> Any:
        if plugin_id in plugin_switches.off_ids_sync():
            logger.info("jobs.skipped reason=plugin_off plugin=%s", plugin_id)
            return None
        return call_next()

    async def async_gate(call_next: Callable[[], Awaitable[Any]], context: Any, worker: Any) -> Any:
        if await plugin_switches.is_switched_off(plugin_id):
            logger.info("jobs.skipped reason=plugin_off plugin=%s", plugin_id)
            return None
        return await call_next()

    return sync_gate, async_gate


def gate_plugin_tasks(plugin_id: str, blueprint: Blueprint) -> None:
    """Put the switch gate on every task of a plugin's blueprint (outermost)."""
    sync_gate, async_gate = _switch_gates(plugin_id)
    for task in blueprint.tasks.values():
        gate = async_gate if inspect.iscoroutinefunction(task.func) else sync_gate
        task.task_middleware.insert(0, gate)


def core_blueprints(settings: Settings | None = None) -> dict[str, Blueprint]:
    """Core's own tasks, under the ``sane`` namespace, built fresh from ``settings``.

    Today that is the demo reset (``sane:demo_reset``), present only with
    ``DEMO`` on; with nothing to run, the result is empty.
    """
    from sane_core.demo.jobs import build_demo_blueprint  # noqa: PLC0415 — demo imports jobs

    blueprint = build_demo_blueprint(settings or get_settings())
    return {} if blueprint is None else {CORE_NAMESPACE: blueprint}


def import_job_modules(modules: Iterable[str]) -> None:
    """Import each module so the blueprints it registers are known."""
    for module in modules:
        importlib.import_module(module)


def build_job_app(
    settings: Settings | None = None,
    *,
    blueprints: dict[str, Blueprint] | None = None,
) -> App:
    """Build a procrastinate App on Sane's database with ``blueprints`` added.

    ``blueprints`` defaults to core's, the registered ones and every loaded
    plugin's.
    A blueprint can join one App only (procrastinate renames its tasks), so
    pass fresh blueprints when building more than one.
    """
    settings = settings or get_settings()
    if blueprints is None:
        core, registered, plugins = (
            core_blueprints(settings),
            registered_blueprints(),
            plugin_blueprints(),
        )
        clash = sorted(set(registered) & set(plugins))
        if clash:
            msg = f"Jobs namespaces {clash} are registered by an app and a plugin."
            raise JobsConfigError(msg)
        if CORE_NAMESPACE in plugins:
            msg = f"A plugin can't use Sane's own jobs namespace {CORE_NAMESPACE!r}."
            raise JobsConfigError(msg)
        blueprints = {**core, **registered, **plugins}
    connector = PsycopgConnector(conninfo=conninfo_from_database_url(settings.database_url))
    app = App(connector=connector)
    for namespace, blueprint in blueprints.items():
        if any(task.blueprint is not blueprint for task in blueprint.tasks.values()):
            msg = (
                f"The jobs blueprint for {namespace!r} already belongs to another job "
                "app; build a fresh blueprint for each app."
            )
            raise JobsConfigError(msg)
        if namespace != CORE_NAMESPACE and plugin_registry.get(namespace) is not None:
            gate_plugin_tasks(namespace, blueprint)
        app.add_tasks_from(blueprint, namespace=namespace)
    logger.info("jobs.app_built tasks=%d", len(app.tasks))
    return app


def get_job_app() -> App:
    """The process-wide job App, built on first use.

    Open it before deferring (``async with get_job_app().open_async(): ...``);
    the worker opens it itself.
    """
    app = _APP.get("app")
    if app is None:
        app = _APP["app"] = build_job_app()
    return app


def reset_jobs_for_testing() -> None:
    """Forget the process-wide App and every registered blueprint."""
    _APP.clear()
    _REGISTERED.clear()
