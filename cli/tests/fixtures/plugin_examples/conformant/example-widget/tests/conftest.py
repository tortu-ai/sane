"""Pytest config for sane-plugin-example-widget.

Behavior + manifest tests instantiate the plugin/adapter classes directly — no
running app. Loader/host integration is tested once, in sane-core's own suite,
against the real installed packages (PLUGIN_DEV.md); a plugin suite never
re-tests the host.
"""

from __future__ import annotations
