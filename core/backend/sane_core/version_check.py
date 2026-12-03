# SPDX-License-Identifier: Apache-2.0
"""Refuse to start on a sane-core the app wasn't built for.

An app declares the Sane it needs in its manifest, the ``[tool.sane]`` table
of its ``pyproject.toml``, under the key ``sane init`` writes::

    [tool.sane]
    sane_core_version = "1.0.0"

A bare version means exactly that release (what ``sane init`` writes and
``sane upgrade`` asks a human to bump). A PEP 440 specifier, such as
``">=1.0,<2"``, accepts any release it matches. :func:`check_sane_version`
runs in ``create_sane_app`` before anything else touches the app, so a
mismatched install stops at startup with an error that names both versions,
instead of running against tables or APIs it doesn't know.

The manifest is found the same way the plugin pin list is:
``SANE_PYPROJECT_PATH`` when set, else the nearest ``pyproject.toml`` with a
``[tool.sane]`` table walking up from the working directory. No manifest, or
one without ``sane_core_version`` (sane-core's own), means no requirement.
"""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from sane_core import __version__
from sane_core.plugins.loader import (
    CORE_DISTRIBUTION,
    _find_pyproject_with_sane_table,
    _parse_pyproject,
)

MANIFEST_KEY = "sane_core_version"


class SaneVersionError(RuntimeError):
    """Hard startup error: the installed sane-core doesn't meet the app's manifest.

    Raised before the app serves anything, so it never reaches a client and
    has no error envelope (like ``PluginLoadError``).
    """


def installed_sane_version() -> str:
    """The installed sane-core release (package metadata, else ``__version__``)."""
    try:
        return importlib.metadata.version(CORE_DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        return __version__


def required_sane_version(pyproject: Path | None = None) -> tuple[Path, str] | None:
    """The manifest's ``sane_core_version`` and the file it came from, if any."""
    path = pyproject or _find_pyproject_with_sane_table()
    if path is None:
        return None
    tool = _parse_pyproject(Path(path)).get("tool")
    sane = tool.get("sane") if isinstance(tool, dict) else None
    value = sane.get(MANIFEST_KEY) if isinstance(sane, dict) else None
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        msg = (
            f"[tool.sane].{MANIFEST_KEY} in {path} must be a version string such as "
            f'"1.0.0" (or a specifier such as ">=1.0,<2"), not {value!r}.'
        )
        raise SaneVersionError(msg)
    return Path(path), value.strip()


def _specifier(path: Path, value: str) -> SpecifierSet:
    try:
        return SpecifierSet(f"=={Version(value)}")
    except InvalidVersion:
        pass
    try:
        return SpecifierSet(value)
    except InvalidSpecifier:
        msg = (
            f"[tool.sane].{MANIFEST_KEY} = {value!r} in {path} is neither a version "
            '("1.0.0") nor a version specifier (">=1.0,<2").'
        )
        raise SaneVersionError(msg) from None


def check_sane_version(pyproject: Path | None = None, installed: str | None = None) -> None:
    """Raise :class:`SaneVersionError` unless the installed sane-core meets the manifest."""
    required = required_sane_version(pyproject)
    if required is None:
        return
    path, value = required
    wanted = _specifier(path, value)
    have = installed or installed_sane_version()
    if not wanted.contains(have, prereleases=True):
        msg = (
            f"This app needs sane-core {value} ([tool.sane].{MANIFEST_KEY} in {path}), "
            f"but sane-core {have} is installed. Install the release the app names, or "
            f"update {MANIFEST_KEY} once the app has been checked against {have} "
            "(sane upgrade)."
        )
        raise SaneVersionError(msg)
