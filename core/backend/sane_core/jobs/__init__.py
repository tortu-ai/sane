# SPDX-License-Identifier: Apache-2.0
"""Background jobs and a scheduler for Sane, on procrastinate (Postgres-backed).

Write tasks on a procrastinate :class:`Blueprint`, register it, and run the
worker with ``python -m sane_core.cli jobs worker``. See ``docs/JOBS.md``.
"""

from procrastinate import Blueprint

from sane_core.jobs.app import (
    CORE_NAMESPACE,
    build_job_app,
    core_blueprints,
    get_job_app,
    import_job_modules,
    plugin_blueprints,
    register_jobs,
    registered_blueprints,
    reset_jobs_for_testing,
)
from sane_core.jobs.conninfo import JOBS_SCHEMA, JobsConfigError, conninfo_from_database_url

__all__ = [
    "CORE_NAMESPACE",
    "JOBS_SCHEMA",
    "Blueprint",
    "JobsConfigError",
    "build_job_app",
    "conninfo_from_database_url",
    "core_blueprints",
    "get_job_app",
    "import_job_modules",
    "plugin_blueprints",
    "register_jobs",
    "registered_blueprints",
    "reset_jobs_for_testing",
]
