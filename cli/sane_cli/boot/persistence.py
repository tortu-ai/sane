"""Persistence durability notice for the closing-step.

Folded in from the standalone sane-boot package when it merged into
``sane boot``. That package ran ``sane-base doctor`` as a subprocess and read
its table; inside sane-cli the same oracle is the doctor check itself, so this
calls it directly. The check is WARN-only, so a gap is a notice on the boot
report and never fails the run.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sane_cli.commands.doctor import build_context
from sane_cli.doctor.checks.persistence import persistence_durable
from sane_cli.doctor.registry import Status
from sane_cli.errors import SaneCliError


@dataclass
class PersistenceStatus:
    """Outcome of a durability probe against a scaffolded or migrated target."""

    durable: bool
    detail: str


def check_persistence(target: Path) -> PersistenceStatus:
    """Run the doctor's ``persistence-durable`` check against *target*.

    When no app manifest can be read, durability is reported as unverified
    (durable=True) rather than as a false alarm.
    """
    try:
        ctx = build_context(target)
    except SaneCliError as exc:
        return PersistenceStatus(durable=True, detail=f"durability unverified ({exc})")
    result = persistence_durable(ctx)
    return PersistenceStatus(durable=result.status == Status.OK, detail=result.detail)
