"""boot-verify — the first leg of the closing-step (open-question #4 / capstone).

Mirrors ``sane init``'s "verify hello-world boots; all-or-nothing" discipline:
the scaffolded/migrated app must be structurally bootable on the substrate.

Stage 1 runs a STRUCTURAL boot-verify (no network, no uvicorn): the DISCOVERED
backend entry point (not an assumed ``backend/app/main.py``) wires
``create_sane_app`` and the ``[tool.sane]`` manifest loads. A real hello-world
boot is the injected ``smoke_fn`` seam.

Tightened after the CF pilot (FIX 3): boot-verify no longer passes over a no-op
shim. It resolves the real entrypoint package, and — when a migration manifest
is present — refuses an EMPTY carry (migrate rewired but no legacy entrypoint was
located) and refuses a shim that fails to mount routers the manifest says were
carried. A structural pass must mean the carried app is actually wired.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sane_cli import manifest as manifest_mod
from sane_cli.boot.entrypoint import references_create_sane_app, resolve_entrypoint
from sane_cli.errors import BootVerifyError

_MIGRATION_MANIFEST_RELPATH = "docs/planning/migration-legacy.json"


@dataclass
class BootVerifyReport:
    target: Path
    adopts_substrate: bool
    manifest_ok: bool
    smoke_ran: bool


def _read_migration_manifest(target: Path) -> dict | None:
    path = target / _MIGRATION_MANIFEST_RELPATH
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def boot_verify(
    target: Path, *, smoke_fn: Callable[[Path], None] | None = None
) -> BootVerifyReport:
    """Confirm the app lands bootable; raise ``BootVerifyError`` if not."""
    backend = target / "backend"

    # FIX 3 — resolve the REAL entrypoint package (named-package aware); a shim
    # written at an unused path can no longer masquerade as a boot.
    entrypoint = resolve_entrypoint(backend)
    if entrypoint is None:
        raise BootVerifyError(
            f"Could not locate the backend entrypoint package under {backend} "
            "(no <package>/main.py that boots a FastAPI app).",
            remedy="Ensure backend/pyproject.toml declares the app package "
            "([tool.sane].app_prefix / hatch packages) and that <package>/main.py exists.",
        )

    main = entrypoint.main_path
    text = main.read_text(encoding="utf-8")
    # AST-detected (P1 fix): a `create_sane_app` mention in a comment/docstring/
    # string literal no longer false-greens a non-adopting shim as bootable.
    adopts = references_create_sane_app(text)
    if not adopts:
        raise BootVerifyError(
            f"{entrypoint.package}/main.py does not boot on the substrate via create_sane_app.",
            remedy="Adopt-not-rebuild (ADR_S0001): wire the app through create_sane_app.",
        )

    loaded, errors, _ = manifest_mod.load(backend / "pyproject.toml")
    if loaded is None:
        detail = "; ".join(str(e) for e in errors) or "manifest missing/invalid"
        raise BootVerifyError(f"[tool.sane] manifest did not load: {detail}.")

    # FIX 3 — for the migrate path, refuse an empty carry / unwired shim.
    migration = _read_migration_manifest(target)
    if migration is not None:
        if migration.get("entrypoint_located") is False:
            raise BootVerifyError(
                "Migration rewired but no legacy entrypoint was located — nothing was "
                "carried (empty carry). The app would boot a bare substrate shell.",
                remedy="Locate the app's real backend entrypoint package "
                "(uvicorn <package>.main:app) and re-run migration.",
            )
        if migration.get("carried_routers") and "extra_routers" not in text:
            raise BootVerifyError(
                "The migration manifest records carried routers, but the shim does not "
                "mount them (no extra_routers wiring in the entrypoint).",
                remedy="Re-run migration; the auto-carry-over did not land in the shim.",
            )

    smoke_ran = False
    if smoke_fn is not None:
        smoke_fn(target)  # real hello-world boot (production seam)
        smoke_ran = True
    return BootVerifyReport(
        target=target, adopts_substrate=adopts, manifest_ok=True, smoke_ran=smoke_ran
    )
