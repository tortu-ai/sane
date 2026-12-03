"""SaneCliError hierarchy, mapped to the portfolio-stable exit-code contract.

Exit-code map (contracts/cli-surface.md):

| Code | Meaning                                                              |
|------|----------------------------------------------------------------------|
| 0    | success (including best-effort ``--check`` that couldn't reach feed) |
| 1    | command failed (aborted scaffold, doctor FAIL, invalid manifest,     |
|      | verify infrastructure failure)                                       |
| 2    | usage error — owned by typer/Click, never raised from here           |
| 3    | ``upgrade`` verify ran and found failures (fix phase needed)         |
"""

from __future__ import annotations


class SaneCliError(Exception):
    """Base for every failure the CLI turns into a formatted error + exit code."""

    exit_code: int = 1

    def __init__(self, message: str, *, remedy: str | None = None, title: str = "Error") -> None:
        super().__init__(message)
        self.message = message
        self.remedy = remedy
        self.title = title


class NoAppFoundError(SaneCliError):
    """No ``[tool.sane]`` manifest discovered from CWD upward (FR-005)."""

    def __init__(self) -> None:
        super().__init__(
            "No Sane app found. Searched from the current directory upward for a "
            "pyproject.toml containing a [tool.sane] table.",
            remedy="Run this command inside a Sane app, or scaffold one with 'sane init'.",
            title="No Sane app found",
        )


class ManifestInvalidError(SaneCliError):
    """Manifest present but hand-edited into invalidity — upgrade refuses (FR-003/005)."""

    def __init__(self, problems: list[str]) -> None:
        detail = "; ".join(problems) if problems else "manifest is invalid"
        super().__init__(
            f"The [tool.sane] manifest is invalid: {detail}",
            remedy="Run 'sane doctor' for the field-by-field diagnosis and remedies.",
            title="Invalid manifest",
        )
        self.problems = problems


class ScaffoldError(SaneCliError):
    """A failure inside an init phase; names the phase for the error panel (FR-014)."""

    def __init__(self, phase: str, message: str, *, remedy: str | None = None) -> None:
        super().__init__(message, remedy=remedy, title=f"init failed during: {phase}")
        self.phase = phase


class PreflightError(ScaffoldError):
    """A required tool is missing from PATH — nothing has been written."""

    def __init__(self, message: str, *, remedy: str | None = None) -> None:
        super().__init__("preflight", message, remedy=remedy)


class TargetNotEmptyError(ScaffoldError):
    """Target directory exists and is not empty — refuse before prompting (FR-015)."""

    def __init__(self, target: str) -> None:
        super().__init__(
            "validate-inputs",
            f"Target directory '{target}' already exists and is not empty. "
            "init never scaffolds into a non-empty directory.",
            remedy=f"Choose another name, or move/remove the contents of '{target}' first.",
        )


class StagingResidueError(ScaffoldError):
    """Leftover staging directory from an interrupted earlier init run."""

    def __init__(self, residue: str) -> None:
        super().__init__(
            "validate-inputs",
            f"Leftover staging residue from an interrupted init run detected: '{residue}'.",
            remedy=f"Remove it (rm -rf '{residue}') and retry 'sane init'.",
        )


class InfrastructureError(SaneCliError):
    """upgrade verify could not run (candidate unfetchable, venv unbuildable, ...).

    Distinct from VerifyFailuresError: exit 1 means "the tool couldn't do its
    job", never "your app fails against the candidate". No report is written.
    """

    def __init__(self, message: str, *, remedy: str | None = None) -> None:
        super().__init__(message, remedy=remedy, title="Verify could not run")


class VerifyFailuresError(SaneCliError):
    """Verify ran to completion and found failing suites — exit 3 (FR-024)."""

    exit_code = 3

    def __init__(self, message: str, *, remedy: str | None = None) -> None:
        super().__init__(message, remedy=remedy, title="Verify found failures")


class DirtyWorkingTreeError(SaneCliError):
    """``set-hostname`` refuses to run against an app with uncommitted changes."""

    def __init__(self, app_root) -> None:
        super().__init__(
            f"The app at '{app_root}' has uncommitted changes (dirty git working tree).",
            remedy=("Commit or stash the pending changes, then re-run 'sane set-hostname'."),
            title="Dirty working tree",
        )


class SameHostnameError(SaneCliError):
    """``set-hostname`` refuses a no-op rename (new hostname == current one)."""

    def __init__(self, hostname: str) -> None:
        super().__init__(
            f"'{hostname}' is already the production hostname — nothing to rename.",
            remedy="Pass a different hostname than the one already in the manifest.",
            title="No change",
        )


class BootError(SaneCliError):
    """A failure inside a ``sane boot`` phase; names the phase (T0-4 / #548).

    ``sane boot`` is the onboarding wrapper around ``init``; a BootError means the
    orchestration itself (interview, registration, conformance, closing verify)
    failed, distinct from a ScaffoldError raised by the ``init`` it delegates to.
    """

    def __init__(self, phase: str, message: str, *, remedy: str | None = None) -> None:
        super().__init__(message, remedy=remedy, title=f"boot failed during: {phase}")
        self.phase = phase


class LeaseHeldError(BootError):
    """Principle 116: another agent already holds the repo-creation lease."""

    def __init__(self, repo: str, holder: str, lease_path) -> None:
        super().__init__(
            "acquire-lease",
            f"Repo '{repo}' is already leased by '{holder}' ({lease_path}).",
            remedy=(
                "Wait for the other agent to finish and release the lease, or remove a "
                f"stale lease by hand ('rm {lease_path}') if you are certain it is orphaned."
            ),
        )


class MigrationSourceMissingError(BootError):
    """``--migrate-from`` was given but the source repo does not exist."""

    def __init__(self, source) -> None:
        super().__init__(
            "migrate-prep",
            f"Migration source repo '{source}' does not exist or is not a directory.",
            remedy="Pass an existing repository path to --migrate-from, or drop the flag "
            "to boot a greenfield repo.",
        )


class BootVerifyError(BootError):
    """Closing-step verification found the scaffolded app did not land cleanly."""

    def __init__(self, message: str, *, remedy: str | None = None) -> None:
        super().__init__(
            "closing-verify",
            message,
            remedy=remedy
            or "Inspect the scaffold output above; the target may be partially written.",
        )


class MissingLandingSpotError(SaneCliError):
    """A file ``set-hostname`` expects to re-template is missing from the app."""

    def __init__(self, relative_path: str, app_root) -> None:
        super().__init__(
            f"Expected '{relative_path}' in {app_root} but it is missing.",
            remedy=(
                "This app may predate sane-cli's re-template support for this file — "
                "edit it by hand, or re-scaffold with a current sane-cli."
            ),
            title="Missing expected file",
        )
