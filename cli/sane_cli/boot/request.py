"""``BootRequest`` — the interview result / pre-loaded parameters for one boot.

This is the single value object the orchestrator consumes. It is produced two
ways (mirroring ``sane init``'s interactive vs parameterized modes):

* interactively, by ``interview.run_interview`` (a human runs ``sane boot``);
* non-interactively, by ``interview.from_options`` (a calling agent pre-loaded
  every answer in operator-workflow step 6 — sane boot re-asks nothing).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Open-question #1 resolution: derive ``tier`` from placement when the operator
# doesn't state it. tortu-apps -> app, tortu-tools -> tool, a client folder ->
# client. ``push`` defaults to ``hitl`` (sane-* discipline); ``owner_agent``
# comes from the interview or falls back to the operator.
_TIER_BY_PLACEMENT: dict[str, str] = {
    "tortu-apps": "app",
    "tortu-tools": "tool",
    "tortu-platform": "platform",
}

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(name: str) -> str:
    """Registry-key slug: lowercase, non-alnum runs collapsed to a single ``-``."""
    return _SLUG_RE.sub("-", name.strip().lower()).strip("-")


def derive_tier(placement: str) -> str:
    """Sensible ``tier`` default from placement (open-question #1)."""
    key = (placement or "").strip().lower()
    if key in _TIER_BY_PLACEMENT:
        return _TIER_BY_PLACEMENT[key]
    if "client" in key:
        return "client"
    return "app"


@dataclass
class BootRequest:
    """Everything one ``sane boot`` invocation needs, validated upstream."""

    app_name: str
    app_path: str
    prefix: str
    hostname: str
    placement: str = "tortu-apps"
    owner_agent: str = "operator"
    push: str = "hitl"
    tier: str | None = None
    migrate_from: str | None = None
    founding_docs: str | None = None
    repo_name: str = ""
    extras: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.repo_name:
            self.repo_name = slugify(self.app_name)
        if self.tier is None:
            self.tier = derive_tier(self.placement)

    @property
    def is_migration(self) -> bool:
        return bool(self.migrate_from)

    @property
    def app_path_resolved(self) -> Path:
        return Path(self.app_path).expanduser()

    @property
    def migrate_from_resolved(self) -> Path | None:
        return Path(self.migrate_from).expanduser() if self.migrate_from else None
