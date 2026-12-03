"""A3 private-internals — reaching into another plugin's private modules.

Importing a plugin's *published public API* (its ``__all__``) is sanctioned.
Reaching a plugin's or substrate service's non-public path (leading-underscore
modules/attributes) is forbidden. This couples to a sibling plugin's guts.
"""

from __future__ import annotations

# CONFORMANCE-VIOLATION: A3 private-internals — importing another plugin's
# private `_internal` module rather than its public API.
from sane_plugin_example_widget._internal import stub_detail  # noqa: F401


def describe() -> str:
    return stub_detail("example-rogue")
