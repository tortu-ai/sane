"""Resolution order, fan-out dispatch boundary, SINGLETON enforcement (T005)."""

from __future__ import annotations

import pytest

from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.base import (
    FulfillerContext,
    SocketBinding,
    SocketConfigurationError,
)
from tests.plugins.fixtures import (
    FIXTURE_FANOUT,
    FIXTURE_SINGLETON,
    ExplodingCallPing,
    ExplodingCtorPing,
    GoodPing,
    NoPingMethod,
    OtherGoodPing,
)


def _binding(impl: type, target_id: str | None = None, version: str = "1.0.0") -> SocketBinding:
    return SocketBinding(
        socket="fixture/fanout", socket_version=version, impl=impl, target_id=target_id
    )


# ---------------------------------------------------------------------------
# resolve() determinism + exclusion
# ---------------------------------------------------------------------------


def test_resolve_orders_by_plugin_id_then_target_id() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    # Bind out of order on purpose.
    host.bind("zeta-plugin", _binding(GoodPing, target_id="a-target"))
    host.bind("alpha-plugin", _binding(GoodPing, target_id="b-target"))
    host.bind("alpha-plugin", _binding(OtherGoodPing, target_id="a-target"))

    records = host.resolve(FIXTURE_FANOUT)
    order = [(r.plugin_id, r.binding.target_id) for r in records]
    assert order == [
        ("alpha-plugin", "a-target"),
        ("alpha-plugin", "b-target"),
        ("zeta-plugin", "a-target"),
    ]


def test_excluded_bindings_never_resolve() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    host.bind("plugin-a", _binding(GoodPing, target_id="good"))
    incompatible = host.bind("plugin-a", _binding(GoodPing, target_id="old", version="9.0.0"))
    invalid = host.bind("plugin-a", _binding(NoPingMethod, target_id="shapeless"))
    assert incompatible.compat == "incompatible"
    assert invalid.compat == "invalid"

    records = host.resolve(FIXTURE_FANOUT)
    assert [r.binding.target_id for r in records] == ["good"]


# ---------------------------------------------------------------------------
# FANOUT dispatch boundary
# ---------------------------------------------------------------------------


async def test_dispatch_fanout_isolates_failing_fulfillers() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    host.bind("a-plugin", _binding(GoodPing, target_id="good"))
    host.bind("b-plugin", _binding(ExplodingCallPing, target_id="call-boom"))
    host.bind("c-plugin", _binding(ExplodingCtorPing, target_id="ctor-boom"))
    host.bind("d-plugin", _binding(OtherGoodPing, target_id="also-good"))

    outcomes = await host.dispatch_fanout(FIXTURE_FANOUT, lambda s: s.ping())

    # Outcome order matches resolve order (plugin id, then target id).
    assert [(o.plugin_id, o.target_id) for o in outcomes] == [
        ("a-plugin", "good"),
        ("b-plugin", "call-boom"),
        ("c-plugin", "ctor-boom"),
        ("d-plugin", "also-good"),
    ]
    by_plugin = {o.plugin_id: o for o in outcomes}
    assert by_plugin["a-plugin"].ok is True
    assert by_plugin["a-plugin"].result == "pong"
    assert by_plugin["d-plugin"].ok is True

    # A raising call AND a raising constructor both yield ok=False without
    # aborting the healthy fulfillers.
    for failed_id, marker in (("b-plugin", "ping blew up"), ("c-plugin", "constructor blew up")):
        outcome = by_plugin[failed_id]
        assert outcome.ok is False
        assert outcome.result is None
        assert marker in (outcome.error or "")
        # Secret-free: the raising frame holds a credential-shaped local.
        assert "hunter2" not in (outcome.error or "")


async def test_dispatch_fanout_with_contexts_selects_and_supplies() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    selected = host.bind("a-plugin", _binding(GoodPing, target_id="selected"))
    host.bind("b-plugin", _binding(OtherGoodPing, target_id="unselected"))

    seen: list[dict] = []

    async def call(fulfiller) -> str:
        seen.append(fulfiller.credentials)
        return await fulfiller.ping()

    ctx = FulfillerContext(credentials={"token": "t"}, target_id="selected")
    outcomes = await host.dispatch_fanout(FIXTURE_FANOUT, call, contexts={selected: ctx})

    assert [o.target_id for o in outcomes] == ["selected"]
    assert seen == [{"token": "t"}]


async def test_dispatch_fanout_empty_socket_returns_empty_list() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    assert await host.dispatch_fanout(FIXTURE_FANOUT, lambda s: s.ping()) == []


# ---------------------------------------------------------------------------
# SINGLETON cardinality
# ---------------------------------------------------------------------------


def _singleton_binding(impl: type) -> SocketBinding:
    return SocketBinding(socket="fixture/singleton", socket_version="1.0.0", impl=impl)


def test_singleton_second_compatible_fulfiller_raises_at_bind() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_SINGLETON)
    host.bind("first-plugin", _singleton_binding(GoodPing))
    with pytest.raises(SocketConfigurationError, match="SINGLETON"):
        host.bind("second-plugin", _singleton_binding(OtherGoodPing))


def test_singleton_substrate_default_resolves_when_no_plugin_overrides() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_SINGLETON)
    default = host.register_default(FIXTURE_SINGLETON, _singleton_binding(GoodPing))

    records = host.resolve(FIXTURE_SINGLETON)
    assert records == [default]
    assert records[0].plugin_id == "sane-core"


def test_singleton_plugin_override_beats_substrate_default() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_SINGLETON)
    host.register_default(FIXTURE_SINGLETON, _singleton_binding(GoodPing))
    override = host.bind("override-plugin", _singleton_binding(OtherGoodPing))

    records = host.resolve(FIXTURE_SINGLETON)
    assert records == [override]
