"""Shared rich consoles + error-panel helpers.

Contract: reports/tables/deltas go to stdout; all error text goes to stderr.
rich degrades color/boxes automatically when the stream is not a TTY and
respects NO_COLOR.
"""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel

from sane_cli.errors import SaneCliError

stdout = Console()
stderr = Console(stderr=True)


def error_panel(message: str, *, title: str = "Error", remedy: str | None = None) -> None:
    """Render a red error panel on stderr."""
    body = message
    if remedy:
        body += f"\n\n[bold]Next step:[/bold] {remedy}"
    stderr.print(Panel(body, title=f"[bold red]{title}[/bold red]", border_style="red"))


def warn_panel(message: str, *, title: str = "Warning") -> None:
    """Render a yellow warning panel on stdout (best-effort notices are output)."""
    stdout.print(Panel(message, title=f"[bold yellow]{title}[/bold yellow]", border_style="yellow"))


def print_sane_cli_error(exc: SaneCliError) -> None:
    """Render a SaneCliError as its error panel."""
    error_panel(exc.message, title=exc.title, remedy=exc.remedy)
