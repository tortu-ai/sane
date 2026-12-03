"""A real round trip on Postgres: defer a task, run the worker, see it done.

One database for the module, migrated to head with Alembic, so this also
proves migration d24ca4ea7cc2 builds a working procrastinate schema. Each
test uses its own queue so leftover jobs never cross tests.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Iterator

import pytest
from procrastinate import Blueprint
from procrastinate.periodic import PeriodicDeferrer

from sane_core.cli.__main__ import main
from sane_core.config import get_settings
from sane_core.jobs import JOBS_SCHEMA, build_job_app
from tests.conftest import create_database, database_url, drop_database
from tests.test_migration_app_type import _alembic, _rows, _tables


@pytest.fixture(scope="module")
def jobs_db() -> Iterator[str]:
    """A database migrated to head (Sane's tables plus the procrastinate schema)."""
    name = asyncio.run(create_database())
    url = database_url(name)
    try:
        _alembic(url, "upgrade", "head")
        yield url
    finally:
        asyncio.run(drop_database(name))


@pytest.fixture
def jobs_url(jobs_db: str, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DATABASE_URL", jobs_db)
    get_settings.cache_clear()
    return jobs_db


async def test_migration_puts_procrastinate_in_its_own_schema(jobs_url: str) -> None:
    rows = await _rows(
        jobs_url, "SELECT tablename FROM pg_tables WHERE schemaname = $1", JOBS_SCHEMA
    )
    assert {name for (name,) in rows} == {
        "procrastinate_jobs",
        "procrastinate_events",
        "procrastinate_periodic_defers",
        "procrastinate_workers",
    }
    assert not any(name.startswith("procrastinate") for name in await _tables(jobs_url))


async def test_defer_then_work(jobs_url: str) -> None:
    done: list[tuple[str, int]] = []
    blueprint = Blueprint()

    @blueprint.task(name="add", queue="roundtrip")
    async def add(label: str, n: int) -> None:
        done.append((label, n))

    app = build_job_app(blueprints={"test": blueprint})
    async with app.open_async():
        job_id = await add.defer_async(label="a", n=1)
        await app.configure_task("test:add").defer_async(label="b", n=2)
        await app.run_worker_async(queues=["roundtrip"], wait=False, install_signal_handlers=False)
        jobs = await app.job_manager.list_jobs_async(queue="roundtrip")

    assert sorted(done) == [("a", 1), ("b", 2)]
    assert {job.status for job in jobs} == {"succeeded"}
    assert job_id in {job.id for job in jobs}


async def test_periodic_task_runs_with_its_timestamp(jobs_url: str) -> None:
    seen: list[int] = []
    blueprint = Blueprint()

    @blueprint.periodic(cron="* * * * *")
    @blueprint.task(name="tick", queue="periodic")
    async def tick(timestamp: int) -> None:
        seen.append(timestamp)

    app = build_job_app(blueprints={"test": blueprint})
    (periodic_task,) = app.periodic_registry.periodic_tasks.values()
    async with app.open_async():
        # What the worker's scheduler does each tick, for one known time.
        await PeriodicDeferrer(registry=app.periodic_registry).defer_jobs(
            [(periodic_task, 1_700_000_040)]
        )
        await app.run_worker_async(queues=["periodic"], wait=False, install_signal_handlers=False)

    # The worker's own scheduler may also defer the current minute's tick.
    assert seen[0] == 1_700_000_040
    assert all(stamp % 60 == 0 for stamp in seen)


JOBS_MODULE = "tests.jobs.cli_jobs"


def test_cli_worker_runs_app_tasks(jobs_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """``python -m sane_core.cli jobs worker --once`` imports JOBS_MODULES and works the queue."""
    monkeypatch.setenv("JOBS_MODULES", f" {JOBS_MODULE} , ")
    # Make the worker really import the module, as a fresh process would.
    monkeypatch.delitem(sys.modules, JOBS_MODULE, raising=False)

    async def defer() -> None:
        # Defer by name from an app that doesn't know the task, as a web
        # process that never imported the app's jobs module would.
        app = build_job_app(blueprints={})
        async with app.open_async():
            await app.configure_task("cli:record", queue="cli").defer_async(value="hello")

    asyncio.run(defer())
    assert main(["jobs", "worker", "--once", "--queue", "cli", "--concurrency", "2"]) == 0
    assert sys.modules[JOBS_MODULE].DONE == ["hello"]
