"""sane-cli pre-flight sweeps (Fable ruling ②a — minimal harness in sane-cli).

Home of the **Legacy-Parity sweep** (:mod:`sane_cli.preflight.legacy_parity`):
the deterministic sweep logic that reads sane boot's persisted legacy-surface
manifest and emits the Crucible coverage-report shape. Fable owns the general
Crucible/PRPF harness (Horizon) and will absorb this sweep as a Crucible binding
— the sweep logic is the durable asset; the runner
(:mod:`sane_cli.preflight.run_legacy_parity`) is an explicitly disposable
stopgap that Crucible later subsumes.
"""

from __future__ import annotations

from sane_cli.preflight.legacy_parity import (
    GAP,
    PARITY,
    RETAIN,
    DeterministicScaffoldResolver,
    LegacySurface,
    Verdict,
    VerdictResolver,
    Waiver,
    inventory_surfaces,
    load_manifest,
    run_sweep,
)

__all__ = [
    "PARITY",
    "GAP",
    "RETAIN",
    "LegacySurface",
    "Verdict",
    "VerdictResolver",
    "Waiver",
    "DeterministicScaffoldResolver",
    "inventory_surfaces",
    "run_sweep",
    "load_manifest",
]
