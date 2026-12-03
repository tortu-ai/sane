"""Fixtures for the job tests: clean job registrations and plugin-host state."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from sane_core.jobs import reset_jobs_for_testing
from sane_core.plugins import loader, registry


@pytest.fixture(autouse=True)
def _jobs_state() -> Iterator[None]:
    """Each test starts with no registered blueprints and no job app."""
    reset_jobs_for_testing()
    saved_registry = dict(registry._REGISTRY)
    saved_statuses = list(loader._STATUSES)
    saved_loaded = loader._STATE["loaded"]
    yield
    reset_jobs_for_testing()
    registry._REGISTRY.clear()
    registry._REGISTRY.update(saved_registry)
    loader._STATUSES[:] = saved_statuses
    loader._STATE["loaded"] = saved_loaded
