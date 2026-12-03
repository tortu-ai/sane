"""The init transaction: staged render + guarded rollback (research R5).

Stage A (pure render) happens in a hidden staging directory under the same
parent as the target; any failure deletes staging and leaves the target
absent (or the pre-existing empty directory untouched). On success the
staged tree is promoted into the target via ``os.rename`` (same filesystem).

Stage B (effectful phases: git init, installs, dev-server config,
hello-world) runs in the final location inside a signal-aware guard that on
any failure — including KeyboardInterrupt/SIGTERM — empties the target
directory. Safe because the precondition guarantees init owns every byte in
that directory (FR-014/FR-015, SC-002).
"""

from __future__ import annotations

import os
import secrets
import shutil
import signal
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sane_cli.errors import ScaffoldError, StagingResidueError, TargetNotEmptyError

STAGING_PATTERN = ".{name}.sane-staging-{nonce}"


@dataclass
class Phase:
    """One effectful (Stage B) init phase."""

    name: str
    run: Callable[[], None]


def staging_glob(target: Path) -> str:
    """Glob matching staging siblings for *target* (residue detection)."""
    return STAGING_PATTERN.format(name=target.name, nonce="*")


def find_residue(target: Path) -> Path | None:
    """A leftover staging sibling from an interrupted earlier init run, if any."""
    matches = sorted(target.parent.glob(staging_glob(target)))
    return matches[0] if matches else None


def check_target(target: Path) -> None:
    """Refuse before any write: non-empty target or staging residue (FR-015)."""
    residue = find_residue(target)
    if residue is not None:
        raise StagingResidueError(str(residue))
    if target.exists():
        if not target.is_dir():
            raise TargetNotEmptyError(str(target))
        if any(target.iterdir()):
            raise TargetNotEmptyError(str(target))


def _empty_directory(directory: Path) -> None:
    for entry in directory.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            entry.unlink(missing_ok=True)


class ScaffoldTransaction:
    """Two-stage all-or-nothing scaffold execution for one target directory."""

    def __init__(self, target: Path) -> None:
        self.target = target.resolve()
        self._target_preexisted = self.target.exists()
        nonce = secrets.token_hex(4)
        self.staging = self.target.parent / STAGING_PATTERN.format(
            name=self.target.name, nonce=nonce
        )

    def run_stage_a(self, render: Callable[[Path], None]) -> None:
        """Render into staging; on failure delete staging, leave target absent/empty."""
        check_target(self.target)
        self.staging.mkdir(parents=True)
        try:
            render(self.staging)
        except BaseException:
            shutil.rmtree(self.staging, ignore_errors=True)
            raise
        self._promote()

    def _promote(self) -> None:
        """Atomically move the staged tree into the target (same-parent rename)."""
        if self.target.exists():
            # Pre-existing *empty* directory (guaranteed by check_target).
            self.target.rmdir()
        os.rename(self.staging, self.target)

    def run_stage_b(self, phases: list[Phase]) -> None:
        """Run effectful phases under the guarded, signal-aware rollback."""
        previous_handlers = {}
        for signum in (signal.SIGINT, signal.SIGTERM):
            try:
                previous_handlers[signum] = signal.signal(signum, signal.default_int_handler)
            except ValueError:  # pragma: no cover - non-main-thread execution
                pass
        current: str | None = None
        try:
            for phase in phases:
                current = phase.name
                phase.run()
        except BaseException as exc:
            self.rollback()
            if isinstance(exc, ScaffoldError):
                raise
            if isinstance(exc, KeyboardInterrupt):
                raise ScaffoldError(
                    current or "unknown",
                    "Interrupted (Ctrl-C). The target directory has been emptied.",
                    remedy="Re-run 'sane init' when ready.",
                ) from exc
            raise ScaffoldError(
                current or "unknown",
                f"Unexpected failure: {exc}",
                remedy="Re-run 'sane init' after addressing the cause.",
            ) from exc
        finally:
            for signum, handler in previous_handlers.items():
                signal.signal(signum, handler)

    def rollback(self) -> None:
        """Restore the empty-directory guarantee: target emptied (or removed)."""
        if not self.target.exists():
            return
        if self._target_preexisted:
            _empty_directory(self.target)
        else:
            shutil.rmtree(self.target, ignore_errors=True)
