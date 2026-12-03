"""Socket-conformance test — the substrate's own ``assert_fulfills`` helper.

This is the conformant-by-construction bar: the scaffolded fulfiller proves out
against the real substrate Protocol (parameter names, kinds, and async-ness —
drift ``runtime_checkable`` cannot see). It is green out of the box. Keep it
green as you replace the stub, and add a row per socket you fulfill.
"""

from __future__ import annotations

from sane_core.plugins.sockets.publish import PUBLISH
from sane_core.plugins.sockets.testing import assert_fulfills

from sane_plugin_example_widget import ExampleWidgetAdapter


def test_adapter_fulfills_publish_socket() -> None:
    assert_fulfills(ExampleWidgetAdapter, PUBLISH)
