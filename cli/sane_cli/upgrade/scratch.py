"""uv-managed scratch venvs for the verify phase (research R4, FR-025).

One venv per substrate version at ``~/.sane/venvs/sane-core-<version>/``,
reused across verify runs and across apps. A ``.sane-scratch.json`` stamp
marks integrity: missing/incomplete/mismatched stamps mean the venv is
corrupt and gets rebuilt.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sane_cli import __version__
from sane_cli.errors import InfrastructureError
from sane_cli.paths import venvs_dir
from sane_cli.pin import sane_core_pip_spec
from sane_cli.scaffold.installer import Runner, default_runner

STAMP_NAME = ".sane-scratch.json"
STAMP_SCHEMA = "sane-base/scratch-stamp/v1"


@dataclass(frozen=True)
class ScratchEnv:
    root: Path
    python: Path
    reused: bool


def venv_root(version: str) -> Path:
    return venvs_dir() / f"sane-core-{version}"


def _python_path(root: Path) -> Path:
    return root / "bin" / "python"


def read_stamp(root: Path) -> dict | None:
    try:
        return json.loads((root / STAMP_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_stamp(root: Path, version: str, *, complete: bool, now: datetime | None) -> None:
    stamp = {
        "schema": STAMP_SCHEMA,
        "sane_core_version": version,
        "created_at": (now or datetime.now(timezone.utc)).isoformat(),
        "created_by": f"sane-cli {__version__}",
        "complete": complete,
    }
    (root / STAMP_NAME).write_text(json.dumps(stamp, indent=2), encoding="utf-8")


def is_valid(root: Path, version: str) -> bool:
    """True when the venv exists with a complete, version-matching stamp."""
    if not root.is_dir():
        return False
    stamp = read_stamp(root)
    return (
        stamp is not None
        and stamp.get("complete") is True
        and stamp.get("sane_core_version") == version
    )


def prepare(
    version: str,
    *,
    runner: Runner = default_runner,
    rebuild: bool = False,
    now: datetime | None = None,
) -> ScratchEnv:
    """Create or reuse the scratch venv for *version* (``--rebuild`` forces fresh)."""
    root = venv_root(version)
    if is_valid(root, version) and not rebuild:
        return ScratchEnv(root=root, python=_python_path(root), reused=True)

    if root.exists():
        shutil.rmtree(root, ignore_errors=True)
    root.parent.mkdir(parents=True, exist_ok=True)

    result = runner(["uv", "venv", str(root)])
    if result.returncode != 0:
        raise InfrastructureError(
            f"could not create the scratch venv at {root}: "
            f"{(result.stderr or result.stdout or '').strip()[-500:]}",
            remedy="check that uv works ('uv venv /tmp/probe') and retry",
        )
    _write_stamp(root, version, complete=False, now=now)

    spec = sane_core_pip_spec(version)
    result = runner(["uv", "pip", "install", "--python", str(_python_path(root)), spec])
    if result.returncode != 0:
        raise InfrastructureError(
            f"could not install candidate sane-core {version} into the scratch venv: "
            f"{(result.stderr or result.stdout or '').strip()[-500:]}",
            remedy="check network access to GitHub and that the release tag exists; "
            "retry with 'sane upgrade --rebuild'",
        )
    _write_stamp(root, version, complete=True, now=now)
    return ScratchEnv(root=root, python=_python_path(root), reused=False)
