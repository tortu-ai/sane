"""Input validation + the Jinja2 render context for the *plugin* scaffold.

Sibling of ``scaffold/context.py`` (the app scaffold's context). Everything a
``templates/plugin`` template may reference is derived here, in one place, from
a single operator answer — the plugin id — plus the pinned versions and the
scaffold timestamp.

The derivations encode the one-identifier-everywhere naming contract
(sane-core ``docs/PLUGIN_DEV.md``, ADR_S0005 §3): the plugin id is the
lowercase-kebab source of truth; the pip distribution is ``sane-plugin-<id>``;
the import package is ``sane_plugin_<id_underscored>``; the entry-point name is
the id verbatim.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sane_cli import __version__
from sane_cli.pin import SANE_CORE_PIN

__all__ = [
    "PLUGIN_ID_RULE",
    "validate_plugin_id",
    "build_plugin_context",
]

#: Lowercase-kebab, letter-led, single hyphens only — the id that is the plugin
#: id AND the entry-point name AND the directory name (one identifier
#: everywhere). Matches the monorepo convention (``plugins/publish``,
#: ``plugins/showroom``).
PLUGIN_ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
PLUGIN_ID_RULE = (
    "lowercase ASCII letters and digits joined by single hyphens, starting with "
    "a letter (e.g. 'my-widget')"
)


def validate_plugin_id(value: str) -> str:
    """Return the validated plugin id or raise ValueError with the rule stated."""
    if PLUGIN_ID_RE.match(value) is None:
        raise ValueError(f"Invalid plugin id {value!r}. Rule: {PLUGIN_ID_RULE}.")
    return value


def _pascal(plugin_id: str) -> str:
    return "".join(part.capitalize() for part in plugin_id.split("-"))


def _title(plugin_id: str) -> str:
    return " ".join(part.capitalize() for part in plugin_id.split("-"))


def _core_upper_cap(pin: str) -> str:
    """The exclusive upper bound for the ``sane-core`` dependency spec.

    Mirrors the socket caret rule the substrate itself uses
    (``sane_core.plugins.sockets.base.is_compatible``): while sane-core is
    ``0.x`` a minor may break, so cap at the next minor (``<0.6`` for ``0.5``);
    from ``1.0`` on, minors are compatible, so cap at the next major (``<2``).
    A plugin re-releases deliberately when the cap is bumped — the scaffold
    never auto-widens it.
    """
    core = pin.split("+", 1)[0].split("-", 1)[0]
    major_s, minor_s, *_ = core.split(".")
    major, minor = int(major_s), int(minor_s)
    if major == 0:
        return f"0.{minor + 1}"
    return f"{major + 1}"


def build_plugin_context(plugin_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Build the full render context for the plugin scaffold from a plugin id.

    Derived values are the naming-contract identifiers plus the class/label
    forms the templates need. ``scaffolded_at`` is an ISO 8601 timestamp with
    offset (parity with the app scaffold's context).
    """
    plugin_id = validate_plugin_id(plugin_id)
    timestamp = now if now is not None else datetime.now().astimezone()
    if timestamp.tzinfo is None:
        raise ValueError("scaffold timestamp must carry a UTC offset")
    pascal = _pascal(plugin_id)
    return {
        "plugin_id": plugin_id,
        "import_pkg": "sane_plugin_" + plugin_id.replace("-", "_"),
        "dist_name": "sane-plugin-" + plugin_id,
        "class_name": pascal + "Plugin",
        "adapter_class": pascal + "Adapter",
        "title": _title(plugin_id),
        "sane_core_version": SANE_CORE_PIN,
        "sane_core_cap": _core_upper_cap(SANE_CORE_PIN),
        "sane_cli_version": __version__,
        "scaffolded_at": timestamp.isoformat(),
    }
