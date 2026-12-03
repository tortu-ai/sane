"""An app's jobs module, as JOBS_MODULES would name it (used by test_worker)."""

from __future__ import annotations

from sane_core.jobs import Blueprint, register_jobs

DONE: list[str] = []


jobs = Blueprint()


@jobs.task(name="record", queue="cli")
async def record(value: str) -> None:
    DONE.append(value)


# Importing the module registers its tasks, which is what JOBS_MODULES relies on.
register_jobs("cli", jobs)
