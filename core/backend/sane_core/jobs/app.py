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
  loaded plugin's blueprint is added under the plugin's id. Each of a
  plugin's tasks does nothing while an admin has the plugin switched off
  (:func:`sane_core.plugins.switches.guard_task`).

Periodic tasks are tasks with ``@blueprint.periodic(cron=...)`` on top; the
worker defers them on schedule.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Iterable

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
        if blueprint is None:
            continue
        if status.distribution != plugin_loader.CORE_DISTRIBUTION:
            # Off in settings: the job still comes due and returns at once.
            for task in blueprint.tasks.values():
                task.func = plugin_switches.guard_task(plugin_cls.id, task.func)
        found[plugin_cls.id] = blueprint
    return found


def core_blueprints(settings: Settings | None = None) -> dict[str, Blueprint]:
    """Core's own tasks, under the ``sane`` namespace, built fresh from ``settings``.

    Today that is the demo reset (``sane:demo_reset``), present only with
    ``DEMO`` on, and the restart check (``sane:restart_check``), present only
    with ``APP_RESTART_ENABLED`` on; with nothing to run, the result is empty.
    """
    from sane_core.admin.restart import add_restart_task  # noqa: PLC0415 — imports access
    from sane_core.demo.jobs import build_demo_blueprint  # noqa: PLC0415 — demo imports jobs

    settings = settings or get_settings()
    blueprint = build_demo_blueprint(settings)
    if settings.app_restart_enabled:
        blueprint = add_restart_task(blueprint or Blueprint())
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
