"""Principle 116 repo lease (open-question #3).

A boot is a repo-creation event, so it acquires ``~/.tortu/leases/<repo>.json``
for the duration of the build and releases it in the closing-step — the same
discipline any other agent working a repo follows. The live repo-lock service
isn't reachable from a build/test context, so the on-disk lease file is the
honest local stand-in (and is what the service mirrors); ``LeaseManager`` is a
protocol so a networked lock client can drop in unchanged.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Protocol

from sane_cli.errors import LeaseHeldError

DEFAULT_LEASE_DIR = Path("~/.tortu/leases").expanduser()


class LeaseManager(Protocol):
    """Acquire/release a repo-creation lease; release is idempotent."""

    def acquire(self, repo: str, *, holder: str) -> Path: ...

    def release(self, repo: str, *, holder: str, best_effort: bool = False) -> bool: ...

    def is_held(self, repo: str) -> bool: ...


class FileLeaseManager:
    """Filesystem-backed lease under ``<base_dir>/<repo>.json`` (Principle 116)."""

    def __init__(self, base_dir: Path | str = DEFAULT_LEASE_DIR, *, clock=None) -> None:
        self.base_dir = Path(base_dir).expanduser()
        self._clock = clock or (lambda: datetime.now().astimezone())

    def _path(self, repo: str) -> Path:
        return self.base_dir / f"{repo}.json"

    def acquire(self, repo: str, *, holder: str) -> Path:
        """Write the lease; raise ``LeaseHeldError`` if another holder owns it."""
        path = self._path(repo)
        if path.exists():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                current = {}
            existing_holder = current.get("holder")
            if existing_holder and existing_holder != holder:
                raise LeaseHeldError(repo, existing_holder, path)
            # Same holder re-acquiring (retry / resumed run): idempotent.
        self.base_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "repo": repo,
            "holder": holder,
            "purpose": "sane boot",
            "pid": os.getpid(),
            "acquired_at": self._clock().isoformat(),
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path

    def release(self, repo: str, *, holder: str, best_effort: bool = False) -> bool:
        """Remove the lease file; returns True if a lease was removed.

        Idempotent: releasing an absent lease is a no-op (returns False). With
        ``best_effort`` a foreign holder is tolerated (failure-path cleanup);
        otherwise releasing someone else's lease raises ``LeaseHeldError``.
        """
        path = self._path(repo)
        if not path.exists():
            return False
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            current = {}
        existing_holder = current.get("holder")
        if existing_holder and existing_holder != holder and not best_effort:
            raise LeaseHeldError(repo, existing_holder, path)
        path.unlink(missing_ok=True)
        return True

    def is_held(self, repo: str) -> bool:
        return self._path(repo).exists()
