# foundry

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/foundry/` is the **default Refine-stage plugin** in the **Datamine** pipeline locked in by triage decision D15. Where Quarry acquires raw material, Foundry refines it — classifying, extracting metadata, enriching, deduplicating, and normalizing into structured, queryable assets. The output is what `plugins/factory/` consumes to produce new things.

The Foundry name extends the Quarry/Factory industrial metaphor: a foundry is where raw extracted material gets shaped and tempered before final manufacturing. ADR_H0005's Layer 2 (Processing — Classify / Extract metadata / Enrich / Deduplicate) is the design template; Foundry inherits that pipeline and frames it as the Refine verb.

## What it does

- Implements the **refine-socket** contract from sane-core's socket library (forthcoming S0003 ADR)
- Runs the **processing pipeline** that turns Quarry's raw acquired material into structured assets:
  - **Classify** — categorize material by type (receipt, article, code snippet, conversation, URL, document)
  - **Extract metadata** — pull structured fields from unstructured content (dates, amounts, entities, URLs)
  - **Enrich** — augment with external context (URL fetch for link previews, code context for snippets)
  - **Deduplicate** — detect and flag material already in the knowledge store
  - **Normalize** — produce a common shape downstream consumers (Factory, search, retrieval) can rely on
- Supports both synchronous (manual uploads) and asynchronous (batch adapter sync) refinement
- Inserts **HITL (human-in-the-loop) review gates** at any pipeline step — particularly post-classification, where human confirmation improves accuracy
- Hands refined assets to the Datamine storage layer for retrieval by Factory and other consumers

## Architecture

**Socket**: `datamine.refine` (planned in sane-core/services/sockets/datamine/refine/) — not yet defined in sane-core
**Auto-install**: yes — default Refine-stage plugin for fresh Sane apps
**Hub-install-only**: no — runs anywhere Quarry runs

```
foundry/
├── steps/                # composable pipeline steps
│   ├── classify.py
│   ├── extract_metadata.py
│   ├── enrich.py
│   └── deduplicate.py
├── sane-plugin.json
├── ui/                   # queue + review UI
└── README.md
```

Initial classification is rule-based per ADR_H0005's Step 2 plan; LLM-assisted classification arrives later via the `plugins/lumen/` LLM-provider socket.

## Source references

- [ADR_H0005_Quarry_Module.md](../../../sane-dev/adr/ADR_H0005_Quarry_Module.md) Layer 2 — Processing pipeline design (Classify / Extract / Enrich / Deduplicate). Reframed under Datamine's Refine verb.
- Triage decision **D15** — Datamine umbrella + Quarry/Foundry/Factory stage plugins.
- `sane-core` currently has **no Foundry code** — this is greenfield against the ADR_H0005 reference design.

## Open questions for the Spec-Kit run

1. Does Foundry own its pipeline runtime, or does it delegate to a Datamine-level orchestrator (so Quarry/Foundry/Factory can be chained without Foundry-specific glue)?
2. How are LLM-assisted classification steps wired through `plugins/lumen/`'s socket without making Foundry depend on a specific provider?
3. Where do HITL review gates render — substrate widget library or Foundry-provided widgets per D14?
4. Manifest shape for pipeline-step declaration — pending S0004.
5. How is the Refine output schema versioned so Factory and other consumers can pin against it?

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
