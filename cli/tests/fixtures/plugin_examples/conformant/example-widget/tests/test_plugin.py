"""Manifest-shape tests — instantiate the plugin class directly (no app boot)."""

from __future__ import annotations

from sane_plugin_example_widget import ExampleWidgetPlugin


def test_manifest_shape() -> None:
    manifest = ExampleWidgetPlugin.manifest()
    assert manifest.id == "example-widget"
    assert manifest.name == "Example Widget"
    assert manifest.version == "0.1.0"


def test_plugin_id_matches_entry_point() -> None:
    # The id the host binds to MUST equal the entry-point name in pyproject.toml
    # (== the plugin id == this package's name suffix). Drift here means the
    # host discovers you under one name and binds you under another.
    assert ExampleWidgetPlugin.id == "example-widget"


def test_declares_a_socket_binding() -> None:
    # A registered plugin earns its keep by fulfilling a socket. The scaffold
    # ships one stub binding; keep at least one real one as you build.
    sockets = [binding.socket for binding in ExampleWidgetPlugin.fulfills]
    assert sockets == ["core/publish"]
