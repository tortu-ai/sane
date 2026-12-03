"""sane-plugin-example-rogue — a DELIBERATELY non-conformant plugin.

Negative fixtures for the Crucible D conformance gate. The public surface looks
ordinary; the violations live in the sibling modules (tenancy.py, couplers.py,
unsafe_render.py, store.py) and in plugin.py's imports. See ../README.md.
"""

from sane_plugin_example_rogue.plugin import ExampleRoguePlugin

__all__ = ["ExampleRoguePlugin"]
__version__ = "0.1.0"
