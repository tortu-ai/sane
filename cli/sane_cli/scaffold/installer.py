"""Preflight + subprocess phases: git init, uv sync, pnpm install (FR-011/012/018).

Every subprocess goes through an injectable *runner* so unit tests exercise
the orchestration without real tools; the integration tier runs the real
thing. Captured output is surfaced on failure.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from sane_cli.errors import PreflightError, ScaffoldError

Runner = Callable[..., "subprocess.CompletedProcess[str]"]

REQUIRED_TOOLS: dict[str, str] = {
    "git": "install via https://git-scm.com/downloads (macOS: xcode-select --install)",
    "uv": "install via https://docs.astral.sh/uv/ (standalone installer or pipx install uv)",
    "node": "install an LTS release via https://nodejs.org or your version manager",
    "pnpm": "install via https://pnpm.io/installation (corepack enable pnpm)",
}

OPTIONAL_TOOLS: dict[str, str] = {
    "mkcert": "optional — enables dev HTTPS; https://github.com/FiloSottile/mkcert",
}


def _kill_tree(
    process: subprocess.Popen[str],
) -> None:  # pragma: no cover - exercised in integration tier
    """SIGKILL the child's whole process group (grandchildren included).

    Installers (pnpm, uv) spawn their own children; killing only the direct
    child leaves grandchildren holding the output pipes, which blocks
    ``communicate()`` forever — the Ctrl-C hang the SIGINT e2e test caught.
    """
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()


def default_runner(
    args: Sequence[str], *, cwd: Path | None = None, timeout: float | None = None
) -> subprocess.CompletedProcess[str]:  # pragma: no cover - exercised in integration tier
    """Run an installer in its OWN session (process group).

    ``start_new_session=True`` keeps the operator's Ctrl-C (delivered to the
    CLI's group) away from the installers — the CLI's KeyboardInterrupt is the
    single abort authority: it kills the installer's whole tree, the pipes
    close, and Stage B's guard rolls the target back to empty (FR: partial
    scaffolds are forbidden).
    """
    process = subprocess.Popen(
        list(args),
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        process.wait()
        raise
    except BaseException:  # KeyboardInterrupt / SIGTERM-raised — abort path
        _kill_tree(process)
        process.wait()
        raise
    return subprocess.CompletedProcess(list(args), process.returncode, stdout, stderr)


def preflight(which: Callable[[str], str | None] = shutil.which) -> dict[str, bool]:
    """Verify required tools on PATH; raise PreflightError naming what's missing.

    Returns availability of optional tools (``{"mkcert": bool}``).
    """
    missing = [name for name in REQUIRED_TOOLS if which(name) is None]
    if missing:
        hints = "\n".join(f"  - {name}: {REQUIRED_TOOLS[name]}" for name in missing)
        raise PreflightError(
            f"Required tool(s) missing from PATH: {', '.join(missing)}.\n{hints}",
            remedy="Install the missing tool(s) and re-run 'sane init'. Nothing was written.",
        )
    return {name: which(name) is not None for name in OPTIONAL_TOOLS}


def _fail(phase: str, args: Sequence[str], result: subprocess.CompletedProcess[str]) -> None:
    output = ((result.stderr or "") + "\n" + (result.stdout or "")).strip()
    tail = "\n".join(output.splitlines()[-15:])
    raise ScaffoldError(
        phase,
        f"'{' '.join(args)}' exited {result.returncode}.\n{tail}",
        remedy="Fix the underlying cause and re-run 'sane init' (the target was cleaned).",
    )


def git_init(target: Path, context: dict, runner: Runner = default_runner) -> None:
    """``git init`` + Sane-tailored first commit (FR-018)."""
    phase = "git-init"
    for args in (["git", "init", "--initial-branch=main"], ["git", "add", "-A"]):
        result = runner(args, cwd=target)
        if result.returncode != 0:
            _fail(phase, args, result)
    message = (
        f"chore(scaffold): sane init {context['app_name']} "
        f"(sane-core {context['sane_core_version']}, sane-cli {context['sane_cli_version']})"
    )
    commit = ["git", "commit", "-m", message]
    result = runner(commit, cwd=target)
    if result.returncode != 0:
        # Retry with an explicit identity for machines without git config.
        fallback = [
            "git",
            "-c",
            "user.name=sane-cli",
            "-c",
            "user.email=scaffold@sane.build",
            "commit",
            "-m",
            message,
        ]
        result = runner(fallback, cwd=target)
        if result.returncode != 0:
            _fail(phase, fallback, result)


def uv_sync(target: Path, runner: Runner = default_runner) -> None:
    """Install backend dependencies (``uv sync`` in backend/)."""
    args = ["uv", "sync"]
    result = runner(args, cwd=target / "backend")
    if result.returncode != 0:
        _fail("install-backend", args, result)


def pnpm_install(target: Path, runner: Runner = default_runner) -> None:
    """Install frontend dependencies (``pnpm install`` in frontend/)."""
    args = ["pnpm", "install"]
    result = runner(args, cwd=target / "frontend")
    if result.returncode != 0:
        _fail("install-frontend", args, result)
