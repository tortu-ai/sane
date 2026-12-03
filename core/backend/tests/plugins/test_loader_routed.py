"""ROUTED cardinality — route-table build, collision detection, longest-match
resolution, and PluginState exclusion (feature 006, tasks.md T004 + T020).

Unit level calls ``host.bind_routed`` / ``host.resolve_page_view`` directly
(the autouse ``_host_state`` fixture snapshots + restores the route table).
The integration case boots the real ``load_plugins()`` path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sane_core.plugins import loader
from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.base import SocketBinding
from sane_core.plugins.sockets.host import (
    BindingRecord,
    RouteCollisionError,
    RouteTableEntry,
)
from tests.plugins.fixtures import (
    CORE_DIST,
    FakeEntryPoint,
    GoodPageView,
    OverlapPageViewPluginA,
    OverlapPageViewPluginB,
    ReservedPrefixPageViewPlugin,
    write_pyproject,
)


def _binding(prefix: str | None, version: str = "1.0.0") -> SocketBinding:
    return SocketBinding(
        socket="core/page-view",
        socket_version=version,
        impl=GoodPageView,
        route_prefix=prefix,
    )


# ---------------------------------------------------------------------------
# Route-table build + resolution
# ---------------------------------------------------------------------------


def test_disjoint_prefixes_both_bind_and_resolve() -> None:
    a = host.bind_routed("plug-a", _binding("/alpha"))
    b = host.bind_routed("plug-b", _binding("/beta"))
    assert a.compat == host.COMPAT_BOUND
    assert b.compat == host.COMPAT_BOUND
    assert host.resolve_page_view("/alpha").plugin_id == "plug-a"  # type: ignore[union-attr]
    assert host.resolve_page_view("/beta").plugin_id == "plug-b"  # type: ignore[union-attr]


def test_prefix_match_not_exact_match() -> None:
    host.bind_routed("plug", _binding("/fixture"))
    entry = host.resolve_page_view("/fixture/deep/sub-path")
    assert entry is not None
    assert entry.plugin_id == "plug"
    assert entry.prefix == "/fixture"


def test_resolution_respects_segment_boundaries() -> None:
    host.bind_routed("shop", _binding("/shop"))
    host.bind_routed("shopping", _binding("/shopping"))
    assert host.resolve_page_view("/shop").plugin_id == "shop"  # type: ignore[union-attr]
    assert host.resolve_page_view("/shop/cart").plugin_id == "shop"  # type: ignore[union-attr]
    assert host.resolve_page_view("/shopping").plugin_id == "shopping"  # type: ignore[union-attr]
    # /shop must NOT swallow /shopper — segment boundary, not raw startswith.
    assert host.resolve_page_view("/shopper") is None


def test_unclaimed_prefix_resolves_to_none() -> None:
    host.bind_routed("plug", _binding("/claimed"))
    assert host.resolve_page_view("/nobody-owns-this") is None
    assert host.resolve_page_view("") is None


def test_longest_prefix_wins_on_nested_table_entries() -> None:
    """Collision rules forbid two overlapping bound prefixes, so the
    longest-match tie-break is exercised by seeding the table directly."""
    outer = RouteTableEntry(
        prefix="/deep",
        plugin_id="outer",
        binding=BindingRecord("outer", _binding("/deep"), host.COMPAT_BOUND),
    )
    inner = RouteTableEntry(
        prefix="/deep/inner",
        plugin_id="inner",
        binding=BindingRecord("inner", _binding("/deep/inner"), host.COMPAT_BOUND),
    )
    host._ROUTE_TABLE["/deep"] = outer
    host._ROUTE_TABLE["/deep/inner"] = inner
    assert host.resolve_page_view("/deep/inner/leaf").plugin_id == "inner"  # type: ignore[union-attr]
    assert host.resolve_page_view("/deep/other").plugin_id == "outer"  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# Collision detection (FR-009) — deterministic startup errors
# ---------------------------------------------------------------------------


def test_overlapping_prefixes_raise_route_collision() -> None:
    host.bind_routed("plug-a", _binding("/a"))
    with pytest.raises(RouteCollisionError, match="overlaps"):
        host.bind_routed("plug-b", _binding("/a/b"))


def test_exact_duplicate_prefix_raises() -> None:
    host.bind_routed("plug-a", _binding("/dup"))
    with pytest.raises(RouteCollisionError):
        host.bind_routed("plug-b", _binding("/dup"))


def test_reserved_substrate_prefix_raises() -> None:
    with pytest.raises(RouteCollisionError, match="reserved"):
        host.bind_routed("plug", _binding("/workspace"))


def test_subpath_of_reserved_prefix_raises() -> None:
    with pytest.raises(RouteCollisionError, match="reserved"):
        host.bind_routed("plug", _binding("/workspace/analytics"))


# ---------------------------------------------------------------------------
# Invalid / excluded ROUTED bindings never enter the route table (FR-011)
# ---------------------------------------------------------------------------


def test_none_route_prefix_is_invalid_and_absent() -> None:
    record = host.bind_routed("plug", _binding(None))
    assert record.compat == host.COMPAT_INVALID
    assert "route_prefix" in record.detail
    assert host.resolve_page_view("/anything") is None


def test_incompatible_version_binding_absent_from_table() -> None:
    record = host.bind_routed("plug", _binding("/verskew", version="9.0.0"))
    assert record.compat == host.COMPAT_INCOMPATIBLE
    assert host.resolve_page_view("/verskew") is None


def test_unknown_socket_routed_binding_is_invalid() -> None:
    record = host.bind_routed(
        "plug",
        SocketBinding(
            socket="core/does-not-exist",
            socket_version="1.0.0",
            impl=GoodPageView,
            route_prefix="/x",
        ),
    )
    assert record.compat == host.COMPAT_INVALID


# ---------------------------------------------------------------------------
# T020 — integration: overlapping/reserved prefixes abort the real loader
# ---------------------------------------------------------------------------


def _run_loader(eps, tmp_path: Path):
    loader.reset_for_testing()
    pyproject = write_pyproject(tmp_path, pins={})
    return loader.load_plugins(
        entry_points_provider=lambda: list(eps),
        pyproject_path=pyproject,
        dist_version_lookup=lambda name: None,
    )


def test_overlapping_plugins_abort_startup(tmp_path: Path) -> None:
    eps = [
        FakeEntryPoint("fixture-overlap-a", OverlapPageViewPluginA, dist=CORE_DIST),
        FakeEntryPoint("fixture-overlap-b", OverlapPageViewPluginB, dist=CORE_DIST),
    ]
    with pytest.raises(RouteCollisionError, match="overlaps"):
        _run_loader(eps, tmp_path)


def test_plugin_claiming_reserved_prefix_aborts_startup(tmp_path: Path) -> None:
    eps = [
        FakeEntryPoint("fixture-reserved-prefix", ReservedPrefixPageViewPlugin, dist=CORE_DIST),
    ]
    with pytest.raises(RouteCollisionError, match="reserved"):
        _run_loader(eps, tmp_path)
