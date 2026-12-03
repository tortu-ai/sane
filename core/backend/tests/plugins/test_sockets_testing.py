"""assert_fulfills conformance matrix (T027 / SC-007).

Since 0.5.0 the reference fulfillers live outside the tree (spec 003) and
their package was never built, so the conformance rows run against the
test-only fake fulfiller (``tests.fakes.blog``). This file keeps the
substrate-side view: the helper itself works, and a fulfiller with the
reference adapter shape conforms.
"""

from __future__ import annotations

import pytest

from sane_core.plugins.sockets.aggregate import AGGREGATE
from sane_core.plugins.sockets.publish import PUBLISH
from sane_core.plugins.sockets.testing import assert_fulfills
from tests.fakes.blog.adapters.ghost import GhostAdapter
from tests.fakes.blog.adapters.medium import MediumAdapter
from tests.fakes.blog.adapters.substack import SubstackAdapter

# ---------------------------------------------------------------------------
# Every reference fulfiller conforms to both v1 sockets
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("adapter_cls", [GhostAdapter, SubstackAdapter, MediumAdapter])
def test_reference_adapters_fulfill_publish(adapter_cls: type) -> None:
    assert_fulfills(adapter_cls, PUBLISH)


@pytest.mark.parametrize("adapter_cls", [GhostAdapter, SubstackAdapter, MediumAdapter])
def test_reference_adapters_fulfill_aggregate(adapter_cls: type) -> None:
    assert_fulfills(adapter_cls, AGGREGATE)


# ---------------------------------------------------------------------------
# Failure matrix — each with a precise signature diff
# ---------------------------------------------------------------------------


def test_wrong_parameter_name_fails_with_signature_diff() -> None:
    class WrongName:
        async def publish(self, wrong_name): ...

    with pytest.raises(AssertionError, match="signature mismatch") as excinfo:
        assert_fulfills(WrongName, PUBLISH)
    assert "payload" in str(excinfo.value)
    assert "wrong_name" in str(excinfo.value)


def test_missing_async_fails() -> None:
    class SyncPublish:
        def publish(self, payload): ...

    with pytest.raises(AssertionError, match="async"):
        assert_fulfills(SyncPublish, PUBLISH)


def test_extra_required_parameter_fails() -> None:
    class ExtraParam:
        async def publish(self, payload, extra): ...

    with pytest.raises(AssertionError, match="signature mismatch"):
        assert_fulfills(ExtraParam, PUBLISH)


def test_missing_method_fails() -> None:
    class NoPublish:
        async def get_stats(self): ...

    with pytest.raises(AssertionError, match="publish"):
        assert_fulfills(NoPublish, PUBLISH)


def test_catches_what_runtime_issubclass_accepts() -> None:
    """SC-007: runtime_checkable only sees presence — assert_fulfills sees shape."""

    class PresentButWrong:
        # Sync, wrong parameter name, extra required parameter — but the
        # method *exists*, so the host's runtime check accepts it.
        def publish(self, wrong, extra): ...

    assert issubclass(PresentButWrong, PUBLISH.protocol)  # runtime check passes
    with pytest.raises(AssertionError):
        assert_fulfills(PresentButWrong, PUBLISH)  # conformance check does not
