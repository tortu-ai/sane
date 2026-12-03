"""``sane boot`` — the onboarding wrapper subcommand (#548 stage 1).

Interactive when run by a human on a TTY; fully parameterized when a calling
agent pre-loaded the answers (operator-workflow step 6). Delegates to the
orchestrator with the production dependency defaults.
"""

from __future__ import annotations

import typer
from rich.panel import Panel

from sane_cli.boot import interview as interview_mod
from sane_cli.boot.orchestrator import boot as run_boot
from sane_cli.console import print_sane_cli_error, stdout
from sane_cli.errors import SaneCliError
from sane_cli.scaffold import context as context_mod


def boot_command(
    app_path: str = typer.Argument(
        ..., help="Where the repo/target lives (repo root, or a websites/<sub> container)."
    ),
    name: str | None = typer.Option(None, "--name", help="Project name (skips the name prompt)."),
    prefix: str | None = typer.Option(None, "--prefix", help="App prefix (env vars + dev URL)."),
    hostname: str | None = typer.Option(None, "--hostname", help="Production hostname."),
    placement: str = typer.Option(
        "tortu-apps", "--placement", help="tortu-apps / tortu-tools / tortu-platform / <client>."
    ),
    owner_agent: str = typer.Option("operator", "--owner-agent", help="Registry owner_agent."),
    push: str = typer.Option("hitl", "--push", help="Push policy (default hitl)."),
    tier: str | None = typer.Option(None, "--tier", help="Registry tier (default from placement)."),
    migrate_from: str | None = typer.Option(
        None, "--migrate-from", help="Legacy-layout repo to MIGRATE into the sane layout."
    ),
    founding_docs: str | None = typer.Option(
        None, "--founding-docs", help="Founding docs to land in the repo-local _inbox/."
    ),
) -> None:
    """Onboard a new (or migrated) Sane repo: interview -> init/migrate -> register
    -> conform -> closing-step."""
    if name is not None:
        try:
            name = context_mod.validate_app_name(name)
        except ValueError as exc:
            raise typer.BadParameter(str(exc), param_hint="--name") from exc
    try:
        interactive = interview_mod._stdin_is_tty()
        if not interactive:
            missing = [
                flag
                for flag, val in (("--name", name), ("--prefix", prefix), ("--hostname", hostname))
                if val is None
            ]
            if missing:
                raise typer.BadParameter(
                    f"{', '.join(missing)} required when stdin is not a TTY",
                    param_hint=missing[0],
                )
            request = interview_mod.from_options(
                app_name=name,
                app_path=app_path,
                prefix=prefix,
                hostname=hostname,
                placement=placement,
                owner_agent=owner_agent,
                push=push,
                tier=tier,
                migrate_from=migrate_from,
                founding_docs=founding_docs,
            )
        elif name and prefix and hostname:
            request = interview_mod.from_options(
                app_name=name,
                app_path=app_path,
                prefix=prefix,
                hostname=hostname,
                placement=placement,
                owner_agent=owner_agent,
                push=push,
                tier=tier,
                migrate_from=migrate_from,
                founding_docs=founding_docs,
            )
        else:
            request = interview_mod.run_interview(app_path, owner_agent=owner_agent)
            request.push = push
            request.founding_docs = founding_docs

        report = run_boot(request)

        c = report.closing
        summary = (
            f"[bold]Repo:[/bold] {report.repo} ({report.mode})\n"
            f"[bold]Target:[/bold] {report.target}\n"
            f"[bold]Registered:[/bold] {report.registered} "
            f"(tier {request.tier}, push {request.push})\n"
            f"[bold]Closing-step:[/bold] boot-verify={c.boot_verified} "
            f"registration-confirm={c.registration_confirmed} "
            f"lease-release={c.lease_released} final-conformance={c.conformance_confirmed}\n"
            f"[bold]Branding:[/bold] {report.branding.note}"
        )
        if report.migration is not None:
            m = report.migration
            summary += (
                f"\n[bold]Migrated:[/bold] moved {m.moved}; "
                f"rewired={m.rewired}; manifest-stamped={m.manifest_stamped}; "
                f"legacy-.specify-preserved={m.legacy_specify_preserved}"
            )
        if not c.persistence_durable:
            summary += f"\n[bold yellow]Persistence:[/bold yellow] {c.persistence_detail}"
        stdout.print(Panel(summary, title="[bold green]sane boot complete[/bold green]"))
    except SaneCliError as exc:
        print_sane_cli_error(exc)
        raise typer.Exit(exc.exit_code) from exc
