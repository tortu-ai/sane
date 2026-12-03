"""ReleaseDelta rich renderer: current/behind/ahead/unknown, BREAKING/SECURITY emphasis."""

from __future__ import annotations

from rich.panel import Panel

from sane_cli.console import stdout, warn_panel
from sane_cli.upgrade.releases import Release, ReleaseDelta


def _render_release(release: Release) -> None:
    stdout.print(f"\n[bold]sane-core {release.version}[/bold] — {release.published_at or 'n/a'}")
    if not release.sections:
        stdout.print("  [dim](changelog could not be parsed from the release notes)[/dim]")
        return
    for name, entries in release.sections.items():
        is_breaking_section = "BREAKING" in name.upper()
        is_security_section = name.strip().lower() == "security"
        stdout.print(f"  [bold]{name}[/bold]")
        for entry in entries:
            if is_breaking_section or "BREAKING" in entry:
                stdout.print(f"    [bold red]⚠ {entry}[/bold red]")
            elif is_security_section:
                stdout.print(f"    [bold][SECURITY][/bold] [bold]{entry}[/bold]")
            else:
                stdout.print(f"    - {entry}")


def render_delta(delta: ReleaseDelta) -> None:
    """Render the flag-phase output per contracts/cli-surface.md."""
    if delta.status == "current":
        stdout.print(f"✓ sane-core {delta.pinned} is current.")
        return
    if delta.status == "ahead":
        stdout.print(
            Panel(
                f"Pinned sane-core {delta.pinned} is ahead of the latest published "
                f"release ({delta.latest}) — development state; treated as current.",
                title="[bold]Pin ahead of feed[/bold]",
            )
        )
        return
    if delta.status == "unknown":
        warn_panel(
            f"Could not complete the release check: {delta.reason}\n\n"
            "The flag phase is best-effort — nothing was modified and this is not "
            "an error. Retry when the feed is reachable.",
            title="Release check unavailable",
        )
        return
    # behind
    stdout.print(f"[bold]sane-core {delta.latest} available[/bold] (pinned: {delta.pinned})")
    for release in delta.releases:
        _render_release(release)
    stdout.print(
        "\nNext: [bold]sane upgrade[/bold] runs the verify phase; adoption stays a "
        "manual manifest edit + commit (sane-cli never bumps the pin)."
    )
