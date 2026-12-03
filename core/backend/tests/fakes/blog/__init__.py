"""Test-only blog fulfillers for the ``core/publish`` / ``core/aggregate`` sockets.

The real fulfillers were extracted from the tree in v0.5.0 (commit
bbda598) to ship as ``sane-plugin-publish`` / ``sane-plugin-aggregate``,
which have never been built. These fakes keep the substrate's socket,
publisher and aggregator tests running. They are a fixture, not product
code, and deliberately live under a different import name and
distribution name so a future real package cannot collide with them.

:func:`load_with_fake_blog_plugins` reboots the plugin host through the
real loader (``loader.load_plugins``): the installed ``sane.plugins``
entry points plus two synthetic entry points for the fakes, pin-gated by
a temporary ``[tool.sane.plugins]`` table. Statuses, socket binding
records and the ``/api/v1/plugins`` rows therefore come from the same
code path a real installed plugin takes.
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sane_core.plugins import loader, registry
from sane_core.plugins.loader import PluginStatus
from sane_core.plugins.sockets import host
from tests.fakes.blog.plugins import AggregatePlugin, PublishPlugin
from tests.plugins.fixtures import FakeDistribution, FakeEntryPoint, write_pyproject

FAKE_BLOG_DIST = FakeDistribution(name="sane-test-fake-blog", version="0.1.0")


def fake_blog_entry_points() -> list[FakeEntryPoint]:
    return [
        FakeEntryPoint("publish", PublishPlugin, dist=FAKE_BLOG_DIST),
        FakeEntryPoint("aggregate", AggregatePlugin, dist=FAKE_BLOG_DIST),
    ]


def _entry_points() -> list:
    return [
        *importlib.metadata.entry_points(group=loader.ENTRY_POINT_GROUP),
        *fake_blog_entry_points(),
    ]


def load_with_fake_blog_plugins(tmp_path: Path) -> list[PluginStatus]:
    """Reset the host and run the real loader with the fakes installed + pinned.

    ``api_router=None``: plugin routes already mounted on the process-wide
    v1 router at import stay mounted (and the fakes have none).
    """
    loader.reset_for_testing()
    pyproject = write_pyproject(tmp_path, {FAKE_BLOG_DIST.name: FAKE_BLOG_DIST.version})
    return loader.load_plugins(None, entry_points_provider=_entry_points, pyproject_path=pyproject)


@contextmanager
def preserved_host_state() -> Iterator[None]:
    """Snapshot + restore the whole plugin-host state."""
    saved_registry = dict(registry._REGISTRY)
    saved_statuses = list(loader._STATUSES)
    saved_loaded = loader._STATE["loaded"]
    saved_sockets = dict(host._SOCKETS)
    saved_bindings = {name: list(records) for name, records in host._BINDINGS.items()}
    saved_defaults = dict(host._DEFAULTS)
    saved_route_table = dict(host._ROUTE_TABLE)
    saved_reserved = set(host._RESERVED_PREFIXES)
    try:
        yield
    finally:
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
