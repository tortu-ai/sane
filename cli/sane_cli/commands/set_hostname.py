"""``sane set-hostname <new-hostname>`` — guarded production-hostname rename.

Mirrors the seriousness of a GitHub repo rename: the new value is validated
with the same rule ``init`` uses, the target app's git tree must be clean,
every place ``production_hostname`` actually lands in a scaffolded app is
re-templated in one shot, and the whole thing lands as one clean commit
(``--no-commit`` to skip). A post-change checklist calls out everything this
command deliberately does NOT do (DNS, TLS, reverse proxy, OAuth, peers) —
those stay the operator's.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import typer

from sane_cli import manifest as manifest_mod
from sane_cli.console import print_sane_cli_error, stdout
from sane_cli.errors import (
    DirtyWorkingTreeError,
    ManifestInvalidError,
    MissingLandingSpotError,
    NoAppFoundError,
    SameHostnameError,
    SaneCliError,
)
from sane_cli.manifest import Manifest
from sane_cli.scaffold import context as context_mod
from sane_cli.scaffold.installer import Runner, default_runner

__all__ = ["set_hostname_command"]


@dataclass(frozen=True)
class LandingSpot:
    """A file, relative to the app root, that may embed the literal hostname."""

    relative_path: str
    required: bool


#: Enumerated by reading sane_cli/templates/app/**: every file a rendered
#: scaffold can embed the literal production_hostname value in (beyond the
#: manifest, which is rewritten separately via manifest.write).
#: deploy/docker-compose.prod.yml is always present (required=True); the rest are
#: best-effort so an older/hand-trimmed app doesn't hard-fail the rename over a
#: missing README. The secrets template is .env.example at the app root; apps
#: scaffolded before sane-cli 0.1.0 keep it at config/env.example.
#: (``backend/app/main.py`` is intentionally absent: since the backend adopted
#: ``create_sane_app`` it no longer embeds the literal hostname — CORS and the
#: app manifest derive from the substrate/config, not a hardcoded origin.)
LANDING_SPOTS: tuple[LandingSpot, ...] = (
    LandingSpot(".env.example", required=False),
    LandingSpot("config/env.example", required=False),
    LandingSpot("deploy/docker-compose.prod.yml", required=True),
    LandingSpot("backend/app/config.py", required=False),
    LandingSpot("frontend/app/page.tsx", required=False),
    LandingSpot("README.md", required=False),
    LandingSpot("config/README.md", required=False),
)


@dataclass(frozen=True)
class RewriteResult:
    """One file whose content changed, and how many occurrences were replaced."""

    relative_path: str
    occurrences: int


def _stdin_is_tty() -> bool:
    """TTY detection with a test override (SANE_CLI_ASSUME_TTY), like init."""
    override = os.environ.get("SANE_CLI_ASSUME_TTY")
    if override is not None:
        return override == "1"
    return sys.stdin.isatty()


def _validate_new_hostname(value: str) -> str:
    try:
        return context_mod.validate_hostname(value)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="new_hostname") from exc


def _rewrite_literal(path: Path, old: str, new: str) -> int:
    """Replace every literal occurrence of *old* with *new* in *path*'s text."""
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count:
        path.write_text(text.replace(old, new), encoding="utf-8")
    return count


def _rewrite_landing_spots(app_root: Path, old: str, new: str) -> list[RewriteResult]:
    results: list[RewriteResult] = []
    for spot in LANDING_SPOTS:
        path = app_root / spot.relative_path
        if not path.is_file():
            if spot.required:
                raise MissingLandingSpotError(spot.relative_path, app_root)
            continue
        count = _rewrite_literal(path, old, new)
        if count:
            results.append(RewriteResult(relative_path=spot.relative_path, occurrences=count))
    return results


def _rewrite_manifest(pyproject_path: Path, current: Manifest, new_hostname: str) -> None:
    manifest_mod.write(pyproject_path, replace(current, production_hostname=new_hostname))


def _maybe_rewrite_env(
    app_root: Path,
    old: str,
    new: str,
    *,
    include_env: bool,
    interactive: bool,
) -> RewriteResult | None:
    """Rewrite the live ``.env``, if present, when opted in (flag or prompt)."""
    env_path = app_root / ".env"
    if not env_path.is_file():
        return None
    if not include_env:
        if interactive:
            include_env = typer.confirm(
                f"A live .env was found at {env_path}. Rewrite its "
                f"{old!r} -> {new!r} occurrences too?",
                default=False,
            )
        if not include_env:
            stdout.print(
                f"[yellow]Left {env_path} untouched "
                "(re-run with --include-env to rewrite it too).[/yellow]"
            )
            return None
    count = _rewrite_literal(env_path, old, new)
    return RewriteResult(relative_path=".env", occurrences=count) if count else None


def _git_status_porcelain(app_root: Path, runner: Runner = default_runner) -> str:
    result = runner(["git", "status", "--porcelain"], cwd=app_root)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise SaneCliError(
            f"'git status' failed in {app_root}: {detail}",
            remedy="Ensure the app directory is a git repository (sane init runs 'git init').",
            title="git status failed",
        )
    return result.stdout


def _ensure_clean_tree(app_root: Path, runner: Runner = default_runner) -> None:
    if _git_status_porcelain(app_root, runner).strip():
        raise DirtyWorkingTreeError(app_root)


def _commit(app_root: Path, old: str, new: str, runner: Runner = default_runner) -> None:
    message = f"chore(identity): production hostname {old} -> {new} (sane set-hostname)"
    add = runner(["git", "add", "-A"], cwd=app_root)
    if add.returncode != 0:
        detail = (add.stderr or add.stdout or "").strip()
        raise SaneCliError(
            f"'git add -A' failed in {app_root}: {detail}",
            remedy="Inspect the git repository and retry.",
            title="git add failed",
        )
    commit = runner(["git", "commit", "-m", message], cwd=app_root)
    if commit.returncode != 0:
        # Retry with an explicit identity for machines without git config.
        fallback = runner(
            [
                "git",
                "-c",
                "user.name=sane-cli",
                "-c",
                "user.email=scaffold@sane.build",
                "commit",
                "-m",
                message,
            ],
            cwd=app_root,
        )
        if fallback.returncode != 0:
            detail = (fallback.stderr or fallback.stdout or "").strip()
            raise SaneCliError(
                f"'git commit' failed in {app_root}: {detail}",
                remedy="Inspect the git repository and retry.",
                title="git commit failed",
            )


def _print_checklist(old: str, new: str) -> None:
    stdout.print("\n[bold]Operator checklist — finish the rename outside this repo:[/bold]")
    items = (
        f"DNS: point '{new}' at this app's host (retire or redirect '{old}' on your own schedule).",
        f"TLS: reissue/renew the certificate for '{new}'.",
        f"Reverse proxy: update the router rule from '{old}' to '{new}'.",
        f"OAuth: update any redirect URIs registered with an identity provider "
        f"from '{old}' to '{new}'.",
        f"Peers/hub: notify any Sane hub or peer app that discovered this app's manifest at "
        f"'{old}' — they cached the old URL and won't learn about the rename on their own.",
    )
    for number, item in enumerate(items, start=1):
        stdout.print(f"  {number}. {item}")


def set_hostname_command(
    new_hostname: str = typer.Argument(
        ..., help="The new production hostname (e.g. myapp.example.com)."
    ),
    include_env: bool = typer.Option(
        False,
        "--include-env",
        help="Also rewrite the live .env file, if present, without prompting.",
    ),
    no_commit: bool = typer.Option(
        False, "--no-commit", help="Rewrite the files but skip the automatic git commit."
    ),
) -> None:
    """Rename the production hostname: manifest + every scaffolded landing spot."""
    try:
        new_value = _validate_new_hostname(new_hostname)

        discovered = manifest_mod.discover(Path.cwd())
        if discovered is None:
            raise NoAppFoundError()
        loaded, errors, _ = manifest_mod.load(discovered.pyproject_path)
        if loaded is None:
            raise ManifestInvalidError([str(error) for error in errors])

        old_value = loaded.production_hostname
        if new_value == old_value:
            raise SameHostnameError(new_value)

        app_root = discovered.app_root
        _ensure_clean_tree(app_root)

        rewritten: list[RewriteResult] = []
        _rewrite_manifest(discovered.pyproject_path, loaded, new_value)
        rewritten.append(
            RewriteResult(
                relative_path=str(discovered.pyproject_path.relative_to(app_root)),
                occurrences=1,
            )
        )
        rewritten.extend(_rewrite_landing_spots(app_root, old_value, new_value))
        env_result = _maybe_rewrite_env(
            app_root,
            old_value,
            new_value,
            include_env=include_env,
            interactive=_stdin_is_tty(),
        )
        if env_result is not None:
            rewritten.append(env_result)

        if not no_commit:
            _commit(app_root, old_value, new_value)

        stdout.print(
            f"[bold green]Production hostname renamed:[/bold green] {old_value} -> {new_value}"
        )
        stdout.print("\n[bold]Rewritten:[/bold]")
        for result in rewritten:
            stdout.print(f"  - {result.relative_path} ({result.occurrences} occurrence(s))")
        stdout.print("\n[bold]Committed:[/bold] " + ("no (--no-commit)" if no_commit else "yes"))
        _print_checklist(old_value, new_value)
    except SaneCliError as exc:
        print_sane_cli_error(exc)
        raise typer.Exit(exc.exit_code) from exc
