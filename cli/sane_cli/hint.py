"""Ambient release hint (research R3, cli-surface Global).

At most one line of stdout, only when: the invocation is inside a Sane app,
cache-fresh release data exists (no network is spent ambiently), and the
command otherwise succeeded. Literally silent on every failure; never
affects exit codes.
"""

from __future__ import annotations

from pathlib import Path

from sane_cli import manifest as manifest_mod
from sane_cli.console import stdout
from sane_cli.semver import SemVer


def maybe_print_release_hint(cwd: Path | None = None) -> None:
    """Print the one-line "newer sane-core available" hint, best-effort."""
    try:
        from sane_cli.upgrade import releases

        discovered = manifest_mod.discover(cwd or Path.cwd())
        if discovered is None:
            return
        loaded, errors, _ = manifest_mod.load(discovered.pyproject_path)
        if loaded is None or errors:
            return
        cached = releases.load_cache()
        if cached is None:
            return
        # Same filter as `sane upgrade`: core/v<X.Y.Z> tags only, no drafts or
        # pre-releases (the monorepo feed carries other components too).
        versions = [version for version, _ in releases.core_releases(cached)]
        if not versions:
            return
        latest = max(versions)
        pinned = SemVer.parse(loaded.sane_core_version)
        if latest > pinned:
            stdout.print(
                f"ℹ sane-core {latest} is available (pinned: {pinned}) — run 'sane upgrade --check'"
            )
    except Exception:
        # Ambient check is silent on all failures by contract.
        return
