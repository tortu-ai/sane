"""``sane upgrade [--check] [--rebuild]`` — flag + verify phases (US3/US4).

Neither mode ever writes to the manifest (FR-003; SC-004 asserts
byte-identity). Adoption is always a human edit + commit.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import typer
from rich.table import Table

from sane_cli import __version__
from sane_cli import manifest as manifest_mod
from sane_cli.console import print_sane_cli_error, stdout
from sane_cli.errors import ManifestInvalidError, NoAppFoundError, SaneCliError
from sane_cli.manifest import DiscoveredApp, Manifest
from sane_cli.upgrade import releases, scratch, verify
from sane_cli.upgrade import report as report_mod
from sane_cli.upgrade.delta import render_delta


def _load_app(cwd: Path) -> tuple[DiscoveredApp, Manifest]:
    discovered = manifest_mod.discover(cwd)
    if discovered is None:
        raise NoAppFoundError()
    loaded, errors, _ = manifest_mod.load(discovered.pyproject_path)
    if loaded is None:
        raise ManifestInvalidError([str(error) for error in errors])
    return discovered, loaded


def _run_check(app_manifest: Manifest) -> None:
    delta = releases.get_delta(app_manifest.sane_core_version)
    render_delta(delta)


def _run_verify(discovered: DiscoveredApp, app_manifest: Manifest, rebuild: bool) -> None:
    from sane_cli.errors import InfrastructureError, VerifyFailuresError

    pinned = app_manifest.sane_core_version
    delta = releases.get_delta(pinned)
    if delta.status == "unknown":
        raise InfrastructureError(
            f"could not resolve an upgrade candidate: {delta.reason}",
            remedy="check network access (GITHUB_TOKEN raises rate limits) and retry",
        )
    if delta.status in ("current", "ahead"):
        stdout.print(f"✓ sane-core {pinned} is current — nothing to verify.")
        return
    candidate = delta.latest
    assert candidate is not None

    stdout.print(f"[bold]Verify:[/bold] sane-core {pinned} → {candidate}")
    started_at = datetime.now(timezone.utc)

    stdout.print(f"Preparing scratch venv (~/.sane/venvs/sane-core-{candidate})...")
    env = scratch.prepare(candidate, rebuild=rebuild)
    if env.reused:
        stdout.print("[dim]Reusing cached scratch venv.[/dim]")

    stdout.print("Running substrate + app suites in the scratch environment...")
    suites, migration_delta = verify.run_verify_suites(discovered.app_root, env)
    finished_at = datetime.now(timezone.utc)

    result = report_mod.VerifyReport(
        app=discovered.app_root.name,
        app_prefix=app_manifest.app_prefix,
        pinned_version=pinned,
        candidate_version=candidate,
        sane_cli_version=__version__,
        started_at=started_at,
        finished_at=finished_at,
        suites=suites,
        new_migrations=migration_delta,
    )
    report_path = report_mod.write(discovered.app_root, result)

    table = Table(title=f"Verify — sane-core {pinned} → {candidate}")
    table.add_column("Suite", style="bold")
    table.add_column("Passed")
    table.add_column("Failed")
    table.add_column("Errors")
    table.add_column("Skipped")
    for suite in suites:
        style = "green" if suite.clean else "red"
        table.add_row(
            suite.name,
            f"[{style}]{suite.passed}[/{style}]",
            str(suite.failed),
            str(suite.errors),
            str(suite.skipped),
        )
    stdout.print(table)
    stdout.print(f"Report: {report_path}")

    if result.result == "clean":
        stdout.print(
            "[bold green]Verify clean.[/bold green] To adopt, edit "
            f"[tool.sane].sane_core_version to {candidate} in backend/pyproject.toml "
            "yourself and commit — sane-cli never changes the pin."
        )
        return
    raise VerifyFailuresError(
        f"verify found failing suites against sane-core {candidate}. See the report: {report_path}",
        remedy="fix the failures (fix phase), then re-run 'sane upgrade'",
    )


def upgrade_command(
    check: bool = typer.Option(
        False, "--check", help="Flag phase: best-effort CHANGELOG delta; mutates nothing."
    ),
    rebuild: bool = typer.Option(
        False, "--rebuild", help="Discard the cached scratch venv for the candidate and rebuild."
    ),
) -> None:
    """Run the flag (--check) or verify phase of flag → verify → fix → adopt."""
    try:
        discovered, app_manifest = _load_app(Path.cwd())
        if check:
            _run_check(app_manifest)
        else:
            _run_verify(discovered, app_manifest, rebuild)
    except SaneCliError as exc:
        print_sane_cli_error(exc)
        raise typer.Exit(exc.exit_code) from exc
