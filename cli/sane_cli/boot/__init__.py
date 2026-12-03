"""sane boot — the onboarding + migration wrapper around ``sane init`` (#548).

``sane-cli`` is the scaffolding CLI (``init``/``upgrade``/``doctor``/
``set-hostname``) that builds the technical foundation of a Sane app.
``sane boot`` is the thin orchestration wrapper *around* it: it interviews the
installer, decides greenfield-vs-migration, acquires a repo lease (Principle
116), registers the repo with the fleet, folds in canon conformance, invokes
``sane init`` (which — post #537 — wires ``create_sane_app`` by default), and
runs the closing verification step before reporting done.

Placement decision (spec open workflow): sane boot ships as a **``boot``
subcommand of the sane-cli CLI** (``sane boot``), housed in this
``sane_cli.boot`` sub-package — not a separate distribution. Rationale: it
reuses init's transaction/scaffold/console/errors machinery directly, keeps a
single spec-kit baseline (see ``conformance``), and matches the WIP author's
placement of ``BootError`` in ``sane_cli.errors``. The MCP-callable
"sane boot" surface is this subcommand invoked as ``sane boot ...``.

STAGE 1 (this build): interview -> greenfield|migrate -> register -> conform
-> ``sane init`` -> closing-step. STAGE 2 (branding: ``brand_repo``/
``brand_app``) is a documented stub — see ``branding``.
"""

from __future__ import annotations

from sane_cli.boot.orchestrator import BootDeps, BootReport, boot
from sane_cli.boot.request import BootRequest

__all__ = ["BootRequest", "BootDeps", "BootReport", "boot"]
