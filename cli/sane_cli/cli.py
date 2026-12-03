"""The ``sane`` command (sane-cli package): root callback (``--version``) + command mounts.

Exit-code contract (contracts/cli-surface.md): 0 success, 1 command failure,
2 usage error (typer-owned), 3 verify-found-failures.
"""

from __future__ import annotations

import typer

from sane_cli import __version__
from sane_cli.boot.command import boot_command
from sane_cli.commands.doctor import doctor_command
from sane_cli.commands.init import init_command
from sane_cli.commands.new_plugin import new_plugin_command
from sane_cli.commands.set_hostname import set_hostname_command
from sane_cli.commands.upgrade import upgrade_command

app = typer.Typer(
    name="sane",
    help="The Sane command (sane-cli) — init, boot, new-plugin, upgrade, doctor, set-hostname.",
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode="rich",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"sane-cli {__version__}")
        raise typer.Exit(0)


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show the sane-cli version and exit.",
    ),
) -> None:
    """sane — create, check and upgrade Sane apps (the sane-cli package)."""


app.command("init")(init_command)
app.command("new-plugin")(new_plugin_command)
app.command("boot")(boot_command)
app.command("upgrade")(upgrade_command)
app.command("doctor")(doctor_command)
app.command("set-hostname")(set_hostname_command)


if __name__ == "__main__":  # pragma: no cover
    app()
