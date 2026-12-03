"""The installer interview (core step 1-2) — build a ``BootRequest``.

Two surfaces, mirroring ``sane init``'s interactive/parameterized duality:

* ``from_options`` — non-interactive: the calling agent pre-loaded every answer
  (operator-workflow step 6). sane boot re-asks nothing.
* ``run_interview`` — interactive: a human runs ``sane boot`` directly and
  is prompted for the broad nature of the project, migration source, placement,
  prefix, and hostname.
"""

from __future__ import annotations

import os
import sys

import typer

from sane_cli.boot.request import BootRequest
from sane_cli.scaffold import context as context_mod


def _stdin_is_tty() -> bool:
    override = os.environ.get("SANE_CLI_ASSUME_TTY")
    if override is not None:
        return override == "1"
    return sys.stdin.isatty()


def from_options(
    *,
    app_name: str,
    app_path: str,
    prefix: str,
    hostname: str,
    placement: str = "tortu-apps",
    owner_agent: str = "operator",
    push: str = "hitl",
    tier: str | None = None,
    migrate_from: str | None = None,
    founding_docs: str | None = None,
) -> BootRequest:
    """Assemble + validate a request from pre-loaded answers (non-interactive)."""
    app_name = context_mod.validate_app_name(app_name)
    prefix = context_mod.validate_prefix(prefix)
    hostname = context_mod.validate_hostname(hostname)
    return BootRequest(
        app_name=app_name,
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


def run_interview(app_path: str, *, owner_agent: str = "operator") -> BootRequest:
    """Interactive interview — prompt the human for the broad project shape."""
    while True:
        try:
            app_name = context_mod.validate_app_name(typer.prompt("Project name"))
            break
        except ValueError as exc:
            typer.echo(str(exc))
    is_migration = typer.confirm(
        "Does this project migrate an existing non-sane repo to sane-cli?", default=False
    )
    migrate_from = None
    if is_migration:
        migrate_from = typer.prompt("Path to the existing (legacy-layout) repo to migrate").strip()
    placement = typer.prompt(
        "Placement (tortu-apps / tortu-tools / tortu-platform / <client>)", default="tortu-apps"
    ).strip()

    while True:
        try:
            prefix = context_mod.validate_prefix(
                typer.prompt("App prefix (env vars + dev URL: <prefix>.localhost)")
            )
            break
        except ValueError as exc:
            typer.echo(str(exc))
    while True:
        try:
            hostname = context_mod.validate_hostname(
                typer.prompt("Production hostname (e.g. myapp.example.com)")
            )
            break
        except ValueError as exc:
            typer.echo(str(exc))

    return BootRequest(
        app_name=app_name,
        app_path=app_path,
        prefix=prefix,
        hostname=hostname,
        placement=placement,
        owner_agent=owner_agent,
        migrate_from=migrate_from,
    )
