"""Fixtures for the plugin-host test package.

The plugin host keeps process-wide state (loader statuses, plugin
registry, socket bindings). Every test in this package snapshots and
restores that state automatically so host experiments never leak into the
rest of the suite (which relies on the built-ins loaded at process start).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from sane_core.plugins import loader, registry
from sane_core.plugins.sockets import host


@pytest.fixture(autouse=True)
def _host_state() -> Iterator[None]:
    """Snapshot + restore the whole plugin-host state around each test."""
    saved_registry = dict(registry._REGISTRY)
    saved_statuses = list(loader._STATUSES)
    saved_loaded = loader._STATE["loaded"]
    saved_sockets = dict(host._SOCKETS)
    saved_bindings = {name: list(records) for name, records in host._BINDINGS.items()}
    saved_defaults = dict(host._DEFAULTS)
    saved_route_table = dict(host._ROUTE_TABLE)
    saved_reserved = set(host._RESERVED_PREFIXES)
    yield
    registry._REGISTRY.clear()
    registry._REGISTRY.update(saved_registry)
    loader._STATUSES[:] = saved_statuses
    loader._STATE["loaded"] = saved_loaded
    host._SOCKETS.clear()
    host._SOCKETS.update(saved_sockets)
    host._BINDINGS.clear()
    host._BINDINGS.update(saved_bindings)
    host._DEFAULTS.clear()
    host._DEFAULTS.update(saved_defaults)
    host._ROUTE_TABLE.clear()
    host._ROUTE_TABLE.update(saved_route_table)
    host._RESERVED_PREFIXES.clear()
    host._RESERVED_PREFIXES.update(saved_reserved)
