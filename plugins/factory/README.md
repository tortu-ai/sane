# factory

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/factory/` is the **default Produce-stage plugin** in the **Datamine** pipeline locked in by triage decision D15. Where Quarry acquires raw material and Foundry refines it, Factory **produces new things** from the refined assets — search results, summaries, compiled reports, generated content, training data, derived datasets. Factory is the consumer end of the Datamine pipeline.

D15 expanded ADR_H0005's Layer 4 (Retrieval) from "search + browse + review" into a broader Produce stage: **"use structured assets to produce new things."** Retrieval (search API, browse UI, review queues) is still part of Factory's scope — but so are downstream productions like report compilation, summary generation, dataset export, and training-corpus extraction.

## What it does

- Implements the **produce-socket** contract from sane-core's socket library (forthcoming S0003 ADR)
- Provides the **retrieval surface** over Datamine's stored assets:
  - **Unified search** (lexical BM25 + optional semantic vector search; ADR_H0005 Layer 3)
  - **Browse / list** with filters and pagination
  - **Item detail** view
  - **Review queues** for HITL-flagged items
- Produces downstream artifacts from refined assets:
  - **Summaries** (single-item or aggregated)
  - **Reports** (compiled across many items)
  - **Datasets** (exported for training, analysis, or interchange)
  - **New content** (generated outputs that re-enter the pipeline as fresh material — the "produce new things" framing)
- Exposes a stable API for cross-plugin consumption (e.g., Helm's dashboard widgets, Ledger's tax-prep workflows, agent plugins that need search over the knowledge store)

## Architecture

**Socket**: `datamine.produce` (planned in sane-core/services/sockets/datamine/produce/) — not yet defined in sane-core
**Auto-install**: yes — default Produce-stage plugin for fresh Sane apps
**Hub-install-only**: no — runs anywhere Quarry + Foundry run

```
factory/
├── producers/            # named production capabilities
│   ├── search.py         # BM25 + optional vector
│   ├── summarize.py
│   ├── report.py
│   └── export.py
├── sane-plugin.json
├── ui/                   # library + search + review UI
└── README.md
```

Vector search is optional per ADR_H0005 — Factory must function with structured queries + BM25 only. Semantic search enhances retrieval but is not a hard dependency, keeping minimum host requirements manageable.

## Source references

- [ADR_H0005_Quarry_Module.md](../../../sane-dev/adr/ADR_H0005_Quarry_Module.md) Layer 4 — Retrieval API surface, expanded by D15 to "use structured assets to produce new things."
- [ADR_H0005_Quarry_Module.md](../../../sane-dev/adr/ADR_H0005_Quarry_Module.md) Layer 3 — Storage patterns (structured query / lexical search / semantic search) that Factory reads from.
- Triage decision **D15** — Datamine umbrella + Quarry/Foundry/Factory stage plugins.
- `sane-core` currently has **no Factory code** — this is greenfield against the ADR_H0005 reference design.

## Open questions for the Spec-Kit run

1. Does Factory subsume the "report generation" + "agent output" workflows that might otherwise live in companion plugins, or stay narrowly focused on search + summarize + export?
2. How does Factory declare its producer capabilities so other plugins can discover and invoke them (a sub-socket pattern?)
3. Vector search dependency strategy — embedded local model (smaller install) vs. `plugins/lumen/`-delegated embedding (uniform provider story)?
4. Manifest shape for producer declaration — pending S0004.
5. Does Factory's UI live in its own pages or render as widgets in the substrate's content frame slot per D14?

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
