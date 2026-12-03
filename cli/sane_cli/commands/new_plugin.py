"""``sane new-plugin <plugin-id>`` — scaffold a registered Sane plugin.

The sanctioned, low-friction path the Sane Conformance Contract (Axis A, clause
A2) requires: standing up a **registered sane-shaped plugin** must be one cheap
command, or the rule breeds inlining. This is that command.

It renders a **conformant-by-construction** plugin package:

* a plain pip distribution declaring ONE ``sane.plugins`` entry point, so the
  plugin host discovers it (no rogue non-plugin process) — A2;
* a clear public API surface (``__init__.__all__``) with private internals
  behind an underscore module, so consumers can't couple to the guts — A3;
* a fulfiller verified against a real substrate socket by ``assert_fulfills``,
  reaching trust boundaries only through inherited substrate gates — B3.

Unlike ``init``, this command is **render-only**: no installs, no network, no
git. All-or-nothing (staged render + guarded rollback), so a failure leaves the
target absent or the pre-existing empty directory untouched.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import typer
from rich.panel import Panel

from sane_cli.console import print_sane_cli_error, stdout
from sane_cli.errors import SaneCliError
from sane_cli.scaffold import plugin_context, render
from sane_cli.scaffold.transaction import ScaffoldTransaction

__all__ = ["new_plugin_command"]


def new_plugin_command(
    plugin_id: str = typer.Argument(
        ..., help="Plugin id: lowercase-kebab, letter-led (e.g. my-widget)."
    ),
    dest: str = typer.Option(
        ".",
        "--dest",
        help="Parent directory to create the <plugin-id>/ package in (default: CWD).",
    ),
) -> None:
    """Scaffold a registered, conformant-by-construction Sane plugin package.

    Creates ``<dest>/<plugin-id>/`` — a ready-to-test plugin distribution. Add
    it to your sane-plugins workspace and ``uv sync`` when you want to run it.
    """
    try:
        try:
            ctx = plugin_context.build_plugin_context(plugin_id, now=datetime.now().astimezone())
        except ValueError as exc:
            # Usage error (exit 2, typer-owned) — the id is malformed.
            raise typer.BadParameter(str(exc), param_hint="plugin_id") from exc

        target = (Path(dest) / ctx["plugin_id"]).resolve()

        transaction = ScaffoldTransaction(target)
        # Stage A only: a pure render into staging, promoted atomically on
        # success. No effectful Stage B — the plugin scaffold touches nothing
        # but its own new directory.
        transaction.run_stage_a(lambda staging: render.render_tree("plugin", staging, ctx))

        summary = (
            f"[bold]Plugin:[/bold] {ctx['dist_name']} ({ctx['plugin_id']})\n"
            f"[bold]Package:[/bold] {target}\n"
            f"[bold]Import package:[/bold] {ctx['import_pkg']}\n"
            f"[bold]Entry point:[/bold] "
            f"[sane.plugins] {ctx['plugin_id']} = "
            f"{ctx['import_pkg']}.plugin:{ctx['class_name']}\n"
            f"[bold]Substrate pin:[/bold] "
            f"sane-core>={ctx['sane_core_version']},<{ctx['sane_core_cap']}\n\n"
            "[bold]Next steps:[/bold]\n"
            f"  1. Add {ctx['dist_name']} to your sane-plugins workspace, then `uv sync`.\n"
            "  2. `pytest` — the conformance skeleton (assert_fulfills) is green out of the box.\n"
            "  3. Swap the stub socket/adapter for your capability (see CONFORMANCE.md).\n"
            "  4. Pin it in your app's [tool.sane.plugins] to activate it."
        )
        stdout.print(Panel(summary, title="[bold green]Plugin scaffolded[/bold green]"))
    except SaneCliError as exc:
        print_sane_cli_error(exc)
        raise typer.Exit(exc.exit_code) from exc
