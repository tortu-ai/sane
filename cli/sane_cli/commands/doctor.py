"""``sane doctor`` — five-check health table, CI-gateable exit codes (US2)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from sane_cli import manifest as manifest_mod
from sane_cli.console import print_sane_cli_error, stdout
from sane_cli.doctor.registry import CheckContext, Status, run_all
from sane_cli.errors import NoAppFoundError, SaneCliError
from sane_cli.hint import maybe_print_release_hint

_STATUS_STYLE = {
    Status.OK: "[green]OK[/green]",
    Status.WARN: "[yellow]WARN[/yellow]",
    Status.FAIL: "[red]FAIL[/red]",
}


def build_context(cwd: Path) -> CheckContext:
    """Discover the app and assemble the read-only check context."""
    discovered = manifest_mod.discover(cwd)
    if discovered is None:
        raise NoAppFoundError()
    loaded, errors, unknown = manifest_mod.load(discovered.pyproject_path)
    table = manifest_mod._read_sane_table(discovered.pyproject_path)
    raw_keys = [str(key) for key in table] if table is not None else []
    return CheckContext(
        app_root=discovered.app_root,
        pyproject_path=discovered.pyproject_path,
        manifest=loaded,
        errors=errors,
        unknown_keys=unknown,
        table_found=table is not None,
        raw_keys=raw_keys,
    )


def doctor_command() -> None:
    """Validate the enclosing Sane app: manifest, plugins, dev-server pattern."""
    try:
        ctx = build_context(Path.cwd())
    except SaneCliError as exc:
        print_sane_cli_error(exc)
        raise typer.Exit(exc.exit_code) from exc

    results = run_all(ctx)

    table = Table(title=f"sane doctor — {ctx.app_root.name}")
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Detail", overflow="fold")
    for check, result in results:
        table.add_row(check.id, _STATUS_STYLE[result.status], result.detail)
    stdout.print(table)

    remedies = [(check, result) for check, result in results if result.status != Status.OK]
    if remedies:
        stdout.print("\n[bold]Next steps:[/bold]")
        for number, (check, result) in enumerate(remedies, start=1):
            remedy = result.remedy or "see the detail column"
            stdout.print(f"  {number}. [{check.id}] {remedy}")

    if any(result.status == Status.FAIL for _, result in results):
        raise typer.Exit(1)
    maybe_print_release_hint(Path.cwd())
