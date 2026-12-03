"""The periodic demo reset on the job worker, and the ``demo`` CLI."""

from __future__ import annotations

import argparse
import sys
from typing import ClassVar

import pytest
from procrastinate import Blueprint
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.cli import demo as cli_demo
from sane_core.cli.__main__ import main
from sane_core.cli.demo import _run_reset, _run_seed
from sane_core.config import get_settings
from sane_core.database import reset_engine
from sane_core.demo import DEMO_SEED, DEMO_USER_EMAILS, get_demo_sign_in_user, seed_demo
from sane_core.demo.jobs import build_demo_blueprint, run_demo_reset
from sane_core.jobs import (
    CORE_NAMESPACE,
    JobsConfigError,
    build_job_app,
    core_blueprints,
    register_jobs,
)
from sane_core.plugins import loader
from sane_core.plugins.base import BasePlugin
from tests.plugins.fixtures import FakeEntryPoint

# -- the periodic job --------------------------------------------------------------


def test_no_core_jobs_with_demo_off() -> None:
    assert build_demo_blueprint() is None
    assert core_blueprints() == {}
    assert "sane:demo_reset" not in build_job_app().tasks


def test_demo_reset_is_scheduled_on_the_cron(demo_on: None, monkeypatch) -> None:
    monkeypatch.setenv("DEMO_RESET_CRON", "*/15 * * * *")
    get_settings.cache_clear()
    app = build_job_app()
    assert "sane:demo_reset" in app.tasks
    schedule = {
        name: periodic.cron for (name, _), periodic in app.periodic_registry.periodic_tasks.items()
    }
    assert schedule == {"sane:demo_reset": "*/15 * * * *"}
    assert app.tasks["sane:demo_reset"].queueing_lock == "sane:demo_reset"


def test_apps_cannot_take_the_core_namespace() -> None:
    with pytest.raises(JobsConfigError, match="Sane's own"):
        register_jobs(CORE_NAMESPACE, Blueprint())


class SanePlugin(BasePlugin):
    id: ClassVar[str] = "sane"
    name: ClassVar[str] = "Impostor"
    version: ClassVar[str] = "0.1.0"

    @classmethod
    def job_blueprint(cls) -> Blueprint | None:
        return Blueprint()

    async def initialize(self) -> None:
        """Nothing to set up."""


def test_plugins_cannot_take_the_core_namespace() -> None:
    loader.reset_for_testing()
    loader.load_plugins(entry_points_provider=lambda: [FakeEntryPoint("sane", SanePlugin)])
    with pytest.raises(JobsConfigError, match="Sane's own jobs namespace"):
        build_job_app()


async def _user_count(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(User))).scalar_one()


async def test_the_task_wipes_and_reseeds(demo_on: None, db_session: AsyncSession) -> None:
    await seed_demo(db_session)
    await db_session.commit()
    before = await get_demo_sign_in_user(db_session)
    assert before is not None
    before_id = before.id

    app = build_job_app()
    await app.tasks["sane:demo_reset"].func(timestamp=1_700_000_000)

    db_session.expire_all()
    after = await get_demo_sign_in_user(db_session)
    assert after is not None
    assert after.id != before_id
    assert await _user_count(db_session) == len(DEMO_USER_EMAILS)


async def test_run_demo_reset_seeds_an_empty_database(
    demo_on: None, db_session: AsyncSession
) -> None:
    result = await run_demo_reset()
    assert result.created is True
    assert await _user_count(db_session) == len(DEMO_USER_EMAILS)


# -- the CLI -----------------------------------------------------------------------
# The handlers are called directly, inside the test's event loop (as the
# connections CLI test does); main() wiring is checked separately.

JOBS_MODULE = "tests.demo.cli_seeders"


@pytest.fixture
async def cli_db(db_engine, monkeypatch: pytest.MonkeyPatch):
    """DATABASE_URL at the test database (db_engine set it) and a fresh app seeder module."""
    monkeypatch.setenv("JOBS_MODULES", JOBS_MODULE)
    monkeypatch.delitem(sys.modules, JOBS_MODULE, raising=False)
    get_settings.cache_clear()
    yield
    await reset_engine()


def _seeded() -> list[int]:
    return sys.modules[JOBS_MODULE].SEEDED


async def test_cli_seed_needs_demo_on(cli_db: None, capsys) -> None:
    assert await _run_seed(argparse.Namespace(seed=DEMO_SEED)) == 1
    assert "Demo mode is off" in capsys.readouterr().err


async def test_cli_seed_then_seed_again(demo_on: None, cli_db: None, capsys) -> None:
    assert await _run_seed(argparse.Namespace(seed=5)) == 0
    out = capsys.readouterr().out
    assert "Made 3 demo user(s)" in out
    assert "seeders: cli-app" in out
    assert _seeded() == [5]

    assert await _run_seed(argparse.Namespace(seed=5)) == 0
    assert "already there" in capsys.readouterr().out
    assert _seeded() == [5]


async def test_cli_reset(demo_on: None, cli_db: None, capsys) -> None:
    assert await _run_reset(argparse.Namespace(seed=DEMO_SEED)) == 0
    out = capsys.readouterr().out
    assert "Wiped the demo data." in out
    assert "Made 3 demo user(s)" in out


async def test_cli_reset_refused_in_production(
    demo_on: None, cli_db: None, production: None, capsys
) -> None:
    assert await _run_reset(argparse.Namespace(seed=DEMO_SEED)) == 1
    assert "DEMO_ALLOW_PRODUCTION_RESET" in capsys.readouterr().err


def test_cli_parses_demo_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, int]] = []

    async def fake(args: argparse.Namespace) -> int:
        seen.append((args.demo_command, args.seed))
        return 0

    monkeypatch.setattr(cli_demo, "_run_seed", fake)
    monkeypatch.setattr(cli_demo, "_run_reset", fake)
    assert main(["demo", "seed"]) == 0
    assert main(["demo", "reset", "--seed", "9"]) == 0
    assert seen == [("seed", DEMO_SEED), ("reset", 9)]
    with pytest.raises(SystemExit):
        main(["demo"])  # a subcommand is required
