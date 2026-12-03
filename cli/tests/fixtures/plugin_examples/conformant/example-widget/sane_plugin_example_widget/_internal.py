"""PRIVATE internals for sane-plugin-example-widget.

The leading underscore marks this module private (Python convention +
Conformance Contract A3). Put helper logic your plugin/adapters need here — and
do NOT import it from outside this package. Consumers use the public API in
``sane_plugin_example_widget/__init__.py``; the substrate uses the entry point. If an
outside module imports ``sane_plugin_example_widget._internal`` the Crucible A3 detector
flags it RED — that is the locked kitchen door, working as intended.
"""

from __future__ import annotations


def stub_detail(plugin_id: str) -> str:
    """An example private helper — internal to this plugin only."""
    return f"{plugin_id}: stub capability, not yet implemented"
