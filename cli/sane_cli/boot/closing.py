"""The closing-step (open-question #4) — settled by the Fable capstone.

Adopted verbatim from the capstone's conformance rule:

    boot-verify -> registration-confirm -> lease-release -> final-conformance confirm

This is the defined last step the 5-step core spec and 9-step operator workflow
both lacked. It runs only what can be confirmed after the built/migrated result
exists, then reports done back to the calling thread.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sane_cli.boot import conformance, persistence, verify
from sane_cli.boot.lease import LeaseManager
from sane_cli.boot.registry import RegistryClient
from sane_cli.errors import BootError


@dataclass
class ClosingReport:
    boot_verified: bool
    registration_confirmed: bool
    lease_released: bool
    conformance_confirmed: bool
    persistence_durable: bool = True
    persistence_detail: str = ""


def run_closing(
    target: Path,
    repo: str,
    *,
    holder: str,
    registry: RegistryClient,
    lease: LeaseManager,
    verify_fn: Callable[[Path], object] = verify.boot_verify,
    conform_confirm_fn: Callable[[Path], bool] = conformance.confirm_conformance,
    persistence_fn: Callable[[Path], persistence.PersistenceStatus] = persistence.check_persistence,
) -> ClosingReport:
    """Run the four closing legs in order; raise ``BootError`` on any failure.

    A durability notice (WARN-only, never a failure) rides along after
    boot-verify.
    """
    # 1. boot-verify — the app boots on the substrate (all-or-nothing).
    verify_fn(target)
    durability = persistence_fn(target)

    # 2. registration-confirm — the entry actually landed in the registry.
    if not registry.is_registered(repo):
        raise BootError(
            "registration-confirm",
            f"Repo '{repo}' is not present in the fleet registry after registration.",
            remedy="Re-run registration; the registry write did not land.",
        )

    # 3. lease-release — hand the repo back (idempotent).
    released = lease.release(repo, holder=holder)

    # 4. final-conformance confirm — single spec-kit baseline + record present.
    if not conform_confirm_fn(target):
        raise BootError(
            "final-conformance",
            f"Canon conformance is incomplete for '{repo}' (baseline/record missing, "
            "or a legacy .specify baseline was left competing).",
            remedy="Re-run conformance; see the spec-kit merge rule (#2).",
        )

    return ClosingReport(
        boot_verified=True,
        registration_confirmed=True,
        lease_released=released,
        conformance_confirmed=True,
        persistence_durable=durability.durable,
        persistence_detail=durability.detail,
    )
