"""The job worker: ``python -m sane_core.cli jobs worker``.

Runs Sane's background tasks and defers its periodic tasks on schedule. It
loads the plugins (their tasks come with them) and imports ``JOBS_MODULES``
(an app's tasks), then works the queue until stopped (SIGINT / SIGTERM
finish the running jobs first). See :mod:`sane_core.jobs` and docs/JOBS.md.
"""

from __future__ import annotations

import argparse
import logging

from sane_core.config import get_settings
from sane_core.jobs import get_job_app, import_job_modules
from sane_core.observability import configure_logging, init_error_tracking
from sane_core.plugins import loader as plugin_loader

logger = logging.getLogger(__name__)


def add_jobs_subparser(subparsers: argparse._SubParsersAction) -> None:
    jobs = subparsers.add_parser("jobs", help="Background jobs and the scheduler")
    sub = jobs.add_subparsers(dest="jobs_command", required=True)
    worker = sub.add_parser("worker", help="Run tasks and periodic tasks until stopped")
    worker.add_argument(
        "--queue",
        dest="queues",
        action="append",
        metavar="NAME",
        help="Only work this queue (repeat for more). Default: every queue.",
    )
    worker.add_argument(
        "--concurrency",
        type=int,
        default=1,
        metavar="N",
        help="Jobs to run at the same time (default 1).",
    )
    worker.add_argument(
        "--once",
        action="store_true",
        help="Work the jobs that are due now, then exit, instead of waiting for more.",
    )
    worker.set_defaults(func=_run_worker)


async def _run_worker(args: argparse.Namespace) -> int:
    settings = get_settings()
    configure_logging(settings)
    init_error_tracking(settings)
    plugin_loader.ensure_loaded()
    import_job_modules(settings.jobs_module_list)
    app = get_job_app()
    logger.info("jobs.worker_starting tasks=%s", ",".join(sorted(app.tasks)) or "-")
    async with app.open_async():
        await app.run_worker_async(
            queues=args.queues,
            concurrency=max(1, args.concurrency),
            wait=not args.once,
        )
    return 0
