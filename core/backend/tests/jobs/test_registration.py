"""Registering tasks and periodic tasks from core, apps and plugins."""

from __future__ import annotations

from typing import ClassVar

import pytest
from procrastinate import App, Blueprint

from sane_core.jobs import (
    JobsConfigError,
    build_job_app,
    get_job_app,
    plugin_blueprints,
    register_jobs,
    registered_blueprints,
)
from sane_core.plugins import loader
from sane_core.plugins.base import BasePlugin
from tests.plugins.fixtures import FakeEntryPoint


def _blueprint() -> Blueprint:
    blueprint = Blueprint()

    @blueprint.task(name="send_digest")
    async def send_digest(user_id: str) -> str:
        return user_id

    @blueprint.periodic(cron="*/5 * * * *")
    @blueprint.task(name="tidy")
    async def tidy(timestamp: int) -> int:
        return timestamp

    return blueprint


def test_register_jobs_names_tasks_by_namespace() -> None:
    blueprint = _blueprint()
    assert register_jobs("bugout", blueprint) is blueprint
    assert register_jobs("bugout", blueprint) is blueprint  # the same one again is fine
    assert registered_blueprints() == {"bugout": blueprint}

    app = build_job_app()
    assert isinstance(app, App)
    assert {"bugout:send_digest", "bugout:tidy"} <= set(app.tasks)


def test_periodic_tasks_reach_the_app_schedule() -> None:
    app = build_job_app(blueprints={"stax": _blueprint()})
    schedule = {
        task_name: periodic.cron
        for (task_name, _), periodic in app.periodic_registry.periodic_tasks.items()
    }
    assert schedule == {"stax:tidy": "*/5 * * * *"}


@pytest.mark.parametrize("namespace", ["", "a:b"])
def test_bad_namespace_is_refused(namespace: str) -> None:
    with pytest.raises(JobsConfigError, match="non-empty name"):
        register_jobs(namespace, Blueprint())


def test_a_namespace_registers_once() -> None:
    register_jobs("bugout", Blueprint())
    with pytest.raises(JobsConfigError, match="already registered"):
        register_jobs("bugout", Blueprint())


def test_a_blueprint_joins_one_app_only() -> None:
    blueprint = _blueprint()
    build_job_app(blueprints={"bugout": blueprint})
    with pytest.raises(JobsConfigError, match="already belongs to another job app"):
        build_job_app(blueprints={"bugout": blueprint})


def test_get_job_app_is_built_once() -> None:
    register_jobs("bugout", _blueprint())
    app = get_job_app()
    assert get_job_app() is app
    assert "bugout:send_digest" in app.tasks


class JobsPlugin(BasePlugin):
    id: ClassVar[str] = "chores"
    name: ClassVar[str] = "Chores"
    version: ClassVar[str] = "0.1.0"

    @classmethod
    def job_blueprint(cls) -> Blueprint | None:
        return _blueprint()

    async def initialize(self) -> None:
        """Nothing to set up."""


class QuietPlugin(BasePlugin):
    id: ClassVar[str] = "quiet"
    name: ClassVar[str] = "Quiet"
    version: ClassVar[str] = "0.1.0"

    async def initialize(self) -> None:
        """Nothing to set up."""


def _load(*plugins: type[BasePlugin], disabled: tuple[str, ...] = ()) -> None:
    loader.reset_for_testing()
    loader.load_plugins(
        entry_points_provider=lambda: [FakeEntryPoint(p.id, p) for p in plugins],
        disabled=disabled,
    )


def test_loaded_plugins_bring_their_tasks() -> None:
    _load(JobsPlugin, QuietPlugin)
    assert set(plugin_blueprints()) == {"chores"}
    app = build_job_app()
    assert {"chores:send_digest", "chores:tidy"} <= set(app.tasks)
    assert ("chores:tidy", "") in app.periodic_registry.periodic_tasks


def test_disabled_plugins_bring_none() -> None:
    _load(JobsPlugin, disabled=("chores",))
    assert plugin_blueprints() == {}


def test_a_plugin_status_without_a_registered_class_is_skipped() -> None:
    _load(JobsPlugin)
    from sane_core.plugins import registry  # noqa: PLC0415

    registry._REGISTRY.clear()
    assert plugin_blueprints() == {}


def test_an_app_cannot_take_a_plugin_namespace() -> None:
    _load(JobsPlugin)
    register_jobs("chores", Blueprint())
    with pytest.raises(JobsConfigError, match="registered by an app and a plugin"):
        build_job_app()


def test_base_plugin_has_no_jobs_by_default() -> None:
    assert QuietPlugin.job_blueprint() is None
