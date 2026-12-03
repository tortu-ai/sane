"""Durable-artifact locations under the operator's Sane home (``~/.sane``).

``SANE_HOME`` overrides the base directory — used by the test suite to keep
cache and scratch-venv artifacts inside tmp paths, and available to operators
who relocate their home.
"""

from __future__ import annotations

import os
from pathlib import Path


def sane_home() -> Path:
    """The Sane home directory (``$SANE_HOME`` or ``~/.sane``)."""
    override = os.environ.get("SANE_HOME")
    if override:
        return Path(override)
    return Path.home() / ".sane"


def releases_cache_path() -> Path:
    """The GitHub Releases response cache (24h TTL, research R3)."""
    return sane_home() / "cache" / "releases.json"


def venvs_dir() -> Path:
    """Scratch verify venvs, one per substrate version (research R4)."""
    return sane_home() / "venvs"
