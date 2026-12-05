# Background jobs and the scheduler

Sane runs background tasks and periodic tasks (cron) on
[procrastinate](https://procrastinate.readthedocs.io/) 3.12 (MIT), a job
queue that keeps its jobs in Postgres. There is no broker to run: the jobs
sit in the app's own database, and a worker process picks them up. It talks
to Postgres through psycopg 3 (LGPL-3.0, used unmodified as a library).

## The pieces

- **`sane_core.jobs`**: one procrastinate `App` per process
  (`get_job_app()`), built from Sane's settings. Its connection string comes
  from `DATABASE_URL`: the `postgresql+asyncpg://...` URL is turned into a
  libpq one (`conninfo_from_database_url`), with asyncpg's `ssl=` read as
  `sslmode=`. A URL parameter psycopg can't use is refused at startup rather
  than dropped.
- **The `procrastinate` schema**: procrastinate's tables, types and
  functions live in a Postgres schema of their own, next to Sane's tables.
  Alembic migration `d24ca4ea7cc2` creates it from a copy of procrastinate
  3.12.0's `schema.sql` (`backend/sane_core/alembic/sql/`); downgrading drops it and
  every job in it. Job connections set `search_path=procrastinate`, because
  procrastinate writes its SQL without schema names.
- **The worker**: `python -m sane_core.cli jobs worker`. It loads the
  plugins, imports the modules in `JOBS_MODULES`, then runs tasks and defers
  periodic tasks on schedule until SIGINT or SIGTERM (running jobs finish
  first). Options: `--queue NAME` (repeat for more; default every queue),
  `--concurrency N` (default 1), `--once` (work what is due, then exit).
  The compose files run it as the `worker` service.

## Write tasks

Put tasks on a procrastinate `Blueprint` and register it under a namespace.
Task names become `<namespace>:<name>`.

```python
# bugout/jobs.py
from sane_core.jobs import Blueprint, register_jobs

jobs = Blueprint()


@jobs.task(name="send_digest", queue="email", retry=3)
async def send_digest(user_id: str) -> None:
    ...


# Periodic: the worker defers it on this cron schedule and passes the
# scheduled time (a Unix timestamp). A sixth cron field adds seconds.
@jobs.periodic(cron="0 7 * * *")
@jobs.task(name="morning_report", queueing_lock="morning_report")
async def morning_report(timestamp: int) -> None:
    ...


register_jobs("bugout", jobs)
```

Then tell the worker about the module:

```
JOBS_MODULES=bugout.jobs
```

Tasks open their own database session (`sane_core.database.get_sessionmaker()`)
when they need Sane's tables; the job queue's connection is only for the
queue.

### From a plugin

A plugin returns a fresh blueprint from `job_blueprint()`; its tasks are
added under the plugin's id, but only while the plugin is loaded (pinned and
not in `SANE_PLUGINS_DISABLED`). While an admin has the plugin switched off
at `/admin/plugins`, its tasks are skipped when they come up (the job ends
without running them). Build the blueprint inside the method: a
blueprint can join one job app only, and the method is the place to read
the plugin's settings.

```python
class MapsPlugin(BasePlugin):
    @classmethod
    def job_blueprint(cls) -> Blueprint | None:
        return build_job_blueprint()  # None when there is nothing to schedule
```

The maps plugin does this for its feed refresh timer
(`MAPS_FEED_REFRESH_CRON`, off when empty; see its README).

### From core

Core's own tasks live under the `sane` namespace, which apps and plugins
can't take. `sane_core.jobs.core_blueprints()` builds them from the settings
every time a job app is built: today that is the demo reset,
`sane:demo_reset`, on `DEMO_RESET_CRON`, present only with `DEMO` on (see
`DEMO.md`).

## Defer a job

From a request handler or a script, open the app, then defer:

```python
from sane_core.jobs import get_job_app

async with get_job_app().open_async():
    await send_digest.defer_async(user_id=user.id)
```

The module that defines the task must be imported first, so `get_job_app()`
sees its blueprint. To defer a task the process never imported, name it:
`get_job_app().configure_task("bugout:send_digest").defer_async(user_id=...)`.

## Run it

```bash
cd core/backend
uv run alembic upgrade head                      # creates the procrastinate schema
uv run python -m sane_core.cli jobs worker       # until Ctrl+C
```

In Docker, `docker compose up worker` (dev) or the `worker` service in
`docker-compose.prod.yml`. It starts after the backend is healthy, so the
backend has run the migrations first.

## Upgrading procrastinate

procrastinate is pinned to an exact version in `backend/pyproject.toml`
because migration `d24ca4ea7cc2` creates that version's schema. To upgrade:
bump the pin, then add an Alembic migration that runs the new version's
files from `procrastinate/sql/migrations/` (in order, with `search_path` set
to `procrastinate`, as `d24ca4ea7cc2` does), copied beside the migrations so
they never change. Check procrastinate's release notes: some versions ask
for workers to be stopped or upgraded first.

## Limits in this version

- Each process builds its own job app. Deferring from the web process needs
  an `open_async()` around it; nothing opens the queue at web startup.
- There is no screen for jobs. Look in the `procrastinate.procrastinate_jobs`
  table, or use procrastinate's own CLI and shell with the same conninfo.
- Old finished jobs stay in the table. procrastinate's built-in
  `builtin:procrastinate.builtin_tasks.remove_old_jobs` task can clear them;
  nothing schedules it yet.
