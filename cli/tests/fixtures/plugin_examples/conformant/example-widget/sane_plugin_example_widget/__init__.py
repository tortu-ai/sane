"""sane-plugin-example-widget — Example Widget, a registered Sane plugin.

================================ PUBLIC API ================================
This module IS the plugin's published menu. Consumers import ONLY the names in
``__all__`` below; nothing else in this package is public. Modules whose names
start with ``_`` (e.g. ``_internal``) are the private kitchen — reaching into
them from outside this package is a Conformance-Contract A3 violation
("public menu, locked kitchen", Constitution §VI rule 7c).
===========================================================================
"""

from sane_plugin_example_widget.adapters import ExampleWidgetAdapter
from sane_plugin_example_widget.plugin import ExampleWidgetPlugin

__all__ = ["ExampleWidgetPlugin", "ExampleWidgetAdapter"]
__version__ = "0.1.0"
