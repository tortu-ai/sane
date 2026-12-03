"""Thin, DISPOSABLE runner for the Legacy-Parity sweep (Fable ruling ②a).

Explicitly a stopgap. Fable's Crucible/PRPF harness (Horizon) will absorb the
sweep as a Crucible binding — the sweep logic in
:mod:`sane_cli.preflight.legacy_parity` is the durable asset written once; THIS
runner is throwaway and Crucible subsumes it. Keep it minimal.

Usage::

    python -m sane_cli.preflight.run_legacy_parity <app-target-root | manifest.json>

Prints the coverage-report JSON to stdout. Exit code: 0 on greenlight, 1 when
the sweep withholds greenlight, 2 on usage error.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from sane_cli.preflight.legacy_parity import Waiver, load_manifest, run_sweep


def run(
    target: Path | str,
    *,
    resolver=None,
    waivers: list[Waiver] | None = None,
    generated_at: str | None = None,
    now: datetime | None = None,
    smoke_app=None,
    smoke_import: str | None = None,
    probes=None,
) -> dict:
    """Load the manifest for *target* and return the coverage-report dict.

    When ``smoke_app`` (an ASGI app) or ``smoke_import`` (a ``"module:attr"``
    entry point) is supplied, a runtime boot-smoke runs AFTER the static sweep
    and ALWAYS — never short-circuited by the static result (Q3, LOCKED). It is
    folded into the same report as one ``boot-smoke`` surface, so overall
    greenlight = static AND boot-smoke. ``starlette``/``httpx`` are imported only
    in that path, so the static sweep stays dependency-free.
    """
    manifest = load_manifest(target)

    boot_smoke = None
    if smoke_app is not None or smoke_import is not None:
        from sane_cli.preflight import boot_smoke as smoke_mod

        smoke_probes = probes if probes is not None else smoke_mod.default_probes(manifest)
        if smoke_app is not None:
            boot_smoke = smoke_mod.run_boot_smoke(smoke_app, probes=smoke_probes)
        else:
            boot_smoke = smoke_mod.smoke_import(smoke_import, probes=smoke_probes)

    return run_sweep(
        manifest,
        resolver=resolver,
        waivers=waivers,
        generated_at=generated_at,
        now=now,
        boot_smoke=boot_smoke,
    )


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(
            "usage: python -m sane_cli.preflight.run_legacy_parity "
            "<app-target-root | manifest.json>",
            file=sys.stderr,
        )
        return 2
    report = run(args[0])
    print(json.dumps(report, indent=2))
    return 0 if report["greenlight"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
