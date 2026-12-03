"""Socket primitives — specs, bindings, version compat, catalog shape parity (T004/T007)."""

from __future__ import annotations

import dataclasses

import pytest

from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.aggregate import AGGREGATE, PlatformStats, StatsSource
from sane_core.plugins.sockets.base import (
    Cardinality,
    FulfillerContext,
    SocketBinding,
    SocketConfigurationError,
    SocketSpec,
    format_error_summary,
    is_compatible,
    parse_semver,
)
from sane_core.plugins.sockets.publish import PUBLISH, PublishPayload, PublishResult, PublishTarget
from tests.fakes.blog.adapters import base as adapters_base
from tests.plugins.fixtures import (
    FIXTURE_FANOUT,
    GoodPing,
    NoPingMethod,
    PingSource,
)

# ---------------------------------------------------------------------------
# SocketSpec / Cardinality construction
# ---------------------------------------------------------------------------


def test_socket_spec_construction() -> None:
    spec = SocketSpec(
        name="fixture/spec",
        version="1.0.0",
        cardinality=Cardinality.FANOUT,
        protocol=PingSource,
    )
    assert spec.name == "fixture/spec"
    assert spec.cardinality is Cardinality.FANOUT
    assert spec.protocol is PingSource


def test_cardinality_values() -> None:
    assert Cardinality.SINGLETON.value == "singleton"
    assert Cardinality.FANOUT.value == "fanout"


def test_duplicate_socket_name_registration_raises() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    with pytest.raises(SocketConfigurationError, match="already registered"):
        host.register_socket(FIXTURE_FANOUT)


def test_core_catalog_registered_at_import() -> None:
    # sane_core.plugins.sockets registers core/publish + core/aggregate at import
    # (and reset_for_testing restores them).
    host.reset_for_testing()
    assert host.get_socket("core/publish") is PUBLISH
    assert host.get_socket("core/aggregate") is AGGREGATE


# ---------------------------------------------------------------------------
# SocketBinding defaults
# ---------------------------------------------------------------------------


def test_socket_binding_defaults() -> None:
    binding = SocketBinding(socket="fixture/fanout", socket_version="1.0.0", impl=GoodPing)
    assert binding.target_id is None
    assert binding.factory is None


def test_socket_binding_default_factory_builds_platform_adapter_convention() -> None:
    binding = SocketBinding(socket="fixture/fanout", socket_version="1.0.0", impl=GoodPing)
    ctx = FulfillerContext(credentials={"k": "v"}, http_client=None, target_id="t")
    instance = binding.build(ctx)
    assert isinstance(instance, GoodPing)
    assert instance.credentials == {"k": "v"}
    assert instance.http_client is None


def test_socket_binding_explicit_factory_wins() -> None:
    marker = GoodPing({})
    binding = SocketBinding(
        socket="fixture/fanout",
        socket_version="1.0.0",
        impl=GoodPing,
        factory=lambda ctx: marker,
    )
    assert binding.build(FulfillerContext()) is marker


# ---------------------------------------------------------------------------
# Version-compat rule matrix (research R8)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host_version", "binding_version", "expected"),
    [
        # ≥1.0: same MAJOR and host MINOR ≥ binding MINOR.
        ("1.0.0", "1.0.0", True),
        ("1.2.0", "1.0.0", True),
        ("1.2.0", "1.2.9", True),  # patch never matters
        ("1.0.0", "1.2.0", False),  # host older minor
        ("2.0.0", "1.9.0", False),  # major mismatch
        ("1.0.0", "2.0.0", False),
        # 0.x: same MAJOR.MINOR required.
        ("0.2.0", "0.2.5", True),
        ("0.3.0", "0.2.0", False),
        ("0.2.0", "0.3.0", False),
        ("0.2.0", "1.2.0", False),
    ],
)
def test_version_compat_matrix(host_version: str, binding_version: str, expected: bool) -> None:
    assert is_compatible(host_version, binding_version) is expected


def test_parse_semver_rejects_garbage() -> None:
    with pytest.raises(ValueError, match="Invalid SemVer"):
        parse_semver("not-a-version")
    with pytest.raises(ValueError, match="Invalid SemVer"):
        parse_semver("1.2")


# ---------------------------------------------------------------------------
# Binding compat states: bound / incompatible / invalid
# ---------------------------------------------------------------------------


def test_bind_compatible_impl_is_bound() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    record = host.bind(
        "plugin-a",
        SocketBinding(socket="fixture/fanout", socket_version="1.0.0", impl=GoodPing),
    )
    assert record.compat == "bound"


def test_bind_unknown_socket_is_invalid() -> None:
    host.reset_for_testing()
    record = host.bind(
        "plugin-a",
        SocketBinding(socket="no/such-socket", socket_version="1.0.0", impl=GoodPing),
    )
    assert record.compat == "invalid"
    assert "unknown socket" in record.detail


def test_bind_wrong_shape_impl_is_invalid() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    record = host.bind(
        "plugin-a",
        SocketBinding(socket="fixture/fanout", socket_version="1.0.0", impl=NoPingMethod),
    )
    assert record.compat == "invalid"


def test_bind_version_mismatch_is_incompatible() -> None:
    host.reset_for_testing()
    host.register_socket(FIXTURE_FANOUT)
    record = host.bind(
        "plugin-a",
        SocketBinding(socket="fixture/fanout", socket_version="9.0.0", impl=GoodPing),
    )
    assert record.compat == "incompatible"
    assert "9.0.0" in record.detail


# ---------------------------------------------------------------------------
# Secret-free error summary (research R3)
# ---------------------------------------------------------------------------


def test_format_error_summary_class_message_frame_no_locals() -> None:
    secret = "hunter2-super-secret-credential"

    def _boom() -> None:
        local_credential = secret
        assert local_credential
        raise RuntimeError("something broke")

    try:
        _boom()
    except RuntimeError as exc:
        summary = format_error_summary(exc)
    assert summary.startswith("RuntimeError: something broke")
    assert "test_sockets_base.py" in summary
    assert secret not in summary
    assert len(summary) <= 500


# ---------------------------------------------------------------------------
# Catalog shape parity with the adapter data shapes (T007). The real adapters
# left the tree in spec 003 and their package was never built, so parity is
# checked against the test-only fake fulfiller restored from the
# pre-extraction adapter base (tests/fakes/blog/adapters/base.py).
# ---------------------------------------------------------------------------


def _field_names(cls: type) -> list[str]:
    return [f.name for f in dataclasses.fields(cls)]


def test_publish_payload_matches_sane_content_fields_verbatim() -> None:
    assert _field_names(PublishPayload) == _field_names(adapters_base.SaneContent)


def test_publish_result_matches_adapter_publish_result() -> None:
    assert _field_names(PublishResult) == _field_names(adapters_base.PublishResult)


def test_platform_stats_matches_adapter_platform_stats() -> None:
    assert _field_names(PlatformStats) == _field_names(adapters_base.PlatformStats)


def test_publish_socket_spec_constants() -> None:
    assert PUBLISH.name == "core/publish"
    assert PUBLISH.version == "1.0.0"
    assert PUBLISH.cardinality is Cardinality.FANOUT
    assert PUBLISH.protocol is PublishTarget


def test_aggregate_socket_spec_constants() -> None:
    assert AGGREGATE.name == "core/aggregate"
    assert AGGREGATE.version == "1.0.0"
    assert AGGREGATE.cardinality is Cardinality.FANOUT
    assert AGGREGATE.protocol is StatsSource
