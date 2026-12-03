"""The sane boot orchestration flow (#548 stage 1).

    interview -> greenfield | migrate -> register -> canon-conform
              -> [branding: STAGE 2, deferred] -> closing-step

Every external dependency (scaffolder, registry, lease, mover, verify) is an
injectable seam with a production default, so the live-service touchpoints
(Bridge/tortu-MCP registry, repo-lease) are mocked in tests exactly where they
aren't reachable, while production wires the real ones.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sane_cli.boot import branding, closing, conformance
from sane_cli.boot import migrate as migrate_mod
from sane_cli.boot.greenfield import SaneInitScaffolder, Scaffolder
from sane_cli.boot.lease import FileLeaseManager, LeaseManager
from sane_cli.boot.registry import RegistryClient, RepoEntry, TomlRegistryClient
from sane_cli.boot.request import BootRequest
from sane_cli.scaffold import context as context_mod


@dataclass
class BootDeps:
    """Injectable seams — defaults are the real fleet touchpoints."""

    scaffolder: Scaffolder = field(default_factory=SaneInitScaffolder)
    registry: RegistryClient = field(default_factory=TomlRegistryClient)
    lease: LeaseManager = field(default_factory=FileLeaseManager)
    mover: Callable[[Path, Path], None] = migrate_mod.git_aware_move
    verify_fn: Callable[[Path], object] = None  # None -> closing uses the default
    clock: Callable[[], datetime] = None


@dataclass
class BootReport:
    """The done-report handed back to the calling thread."""

    repo: str
    target: Path
    mode: str
    lease_path: Path
    registered: bool
    migration: migrate_mod.MigrationResult | None
    closing: closing.ClosingReport
    branding: branding.BrandingResult


def _copy_founding_docs(request: BootRequest, target: Path) -> None:
    """Land operator-provided founding docs in the repo-local ``_inbox/``.

    Open-question #5 resolution: founding documents handed at interview time go
    to a repo-local ``_inbox/`` (non-cloud, Principle 102), lazily — only when
    ``--founding-docs`` is provided.
    """
    src = Path(request.founding_docs).expanduser() if request.founding_docs else None
    if src is None or not src.exists():
        return
    inbox = target / "_inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    import shutil

    if src.is_dir():
        for item in src.iterdir():
            dest = inbox / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)
    else:
        shutil.copy2(src, inbox / src.name)


def boot(request: BootRequest, deps: BootDeps | None = None) -> BootReport:
    """Run one boot end to end. Raises ``SaneCliError`` subclasses on failure."""
    deps = deps or BootDeps()
    clock = deps.clock or (lambda: datetime.now().astimezone())
    ctx = context_mod.build_context(request.app_name, request.prefix, request.hostname, now=clock())

    # Principle 116: acquire the repo-creation lease for the whole build.
    lease_path = deps.lease.acquire(request.repo_name, holder=request.owner_agent)

    migration: migrate_mod.MigrationResult | None = None
    try:
        # greenfield OR migrate -> both converge on the sane layout + substrate.
        if request.is_migration:
            plan = migrate_mod.plan_migration(
                request.migrate_from_resolved, request.app_path_resolved
            )
            migration = migrate_mod.execute_migration(plan, ctx, mover=deps.mover)
            target = migration.target_root
        else:
            target = deps.scaffolder.scaffold(request, ctx)

        _copy_founding_docs(request, target)

        # step 3 — register with the fleet (repos.toml / Bridge mirror).
        deps.registry.register(RepoEntry.from_request(request))

        # step 4 — canon conformance (spec-kit merge rule #2; conform DURING for
        # migration, reconcile-on-baseline for greenfield).
        conformance.conform(target, request, ctx, now=clock())

        # STAGE 2 branding — deferred stub (brand/ stays lazy, #6).
        branding_result = branding.run_branding(target, apply=False)

        # closing-step (capstone): boot-verify -> registration-confirm ->
        # lease-release -> final-conformance confirm.
        closing_kwargs = {}
        if deps.verify_fn is not None:
            closing_kwargs["verify_fn"] = deps.verify_fn
        closing_report = closing.run_closing(
            target,
            request.repo_name,
            holder=request.owner_agent,
            registry=deps.registry,
            lease=deps.lease,
            **closing_kwargs,
        )
    except BaseException:
        # Never strand the lease on a failed build (closing-step didn't reach
        # its release). Best-effort so a foreign holder can't block cleanup.
        deps.lease.release(request.repo_name, holder=request.owner_agent, best_effort=True)
        raise

    return BootReport(
        repo=request.repo_name,
        target=target,
        mode="migrate" if request.is_migration else "greenfield",
        lease_path=lease_path,
        registered=True,
        migration=migration,
        closing=closing_report,
        branding=branding_result,
    )
