# quarry

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/quarry/` is the **default Acquire-stage plugin** in the **Datamine** pipeline locked in by triage decision D15. Datamine is Sane's umbrella name for the three-stage data lifecycle — **Acquire → Refine → Produce** — with **Storage** as a cross-cutting Layer 0. Quarry owns the Acquire stage: reaching out to configured sources, pulling raw material in, and handing it to the Refine stage (`plugins/foundry/`).

Quarry preserves the canonical design from ADR_H0005 (Layer 1 — Source Adapters), reframed under the new verb naming (Acquire instead of "Source Adapters"). The Quarry brand was deliberately carried forward by D15 because the architectural shape — pluggable connectors that implement `connect / poll / fetch / health` — is exactly what the Datamine acquire-socket needs.

## What it does

- Implements the **acquire-socket** contract from sane-core's socket library (forthcoming S0003 ADR)
- Ships pluggable **source adapters** as internal target adapters:
  - **File adapter** — local filesystem, manual upload/paste (simplest possible source; ADR_H0005 Step 1)
  - **Email adapter** — Gmail / IMAP, with credential delegation through `plugins/oauth-connect/` and `plugins/api-key-connect/` (see [`docs/Harvester_Carryover.md`](./docs/Harvester_Carryover.md))
  - **Chat adapter** — Signal Desktop exports + future messaging platforms (Lode Miner reference)
  - **Codebase adapter** — Git repositories scanned for patterns, APIs, architecture (RxR reference)
  - **Future**: RSS/Feed, Web (URL fetch + extraction), generic REST/GraphQL polling, Calendar
- Provides the common adapter interface: `connect()`, `poll()`, `fetch()`, `health()`
- Hands acquired raw material to the Refine stage via the Datamine pipeline contract
- Delegates credential storage to the substrate's `connections/` Fernet-encrypted store (NOT a Quarry concern)

## Architecture

**Socket**: `datamine.acquire` (planned in sane-core/services/sockets/datamine/acquire/) — not yet defined in sane-core
**Auto-install**: yes — default Acquire-stage plugin for fresh Sane apps
**Hub-install-only**: no — Quarry runs on any node (hub, spoke, or standalone)

```
quarry/
├── adapters/
│   ├── file.py
│   ├── email.py
│   ├── chat.py
│   ├── codebase.py
│   └── ...
├── sane-plugin.json
├── ui/                  # Sources view, queue view, library view
└── README.md
```

## Source references

- [ADR_H0005_Quarry_Module.md](../../../sane-dev/adr/ADR_H0005_Quarry_Module.md) Layer 1 — canonical Source Adapters design. The four-layer architecture (Source Adapters / Processing / Storage / Retrieval) maps to the Datamine triad (acquire / refine / produce + Storage as cross-cutting Layer 0).
- Triage decision **D15** — Datamine umbrella + Quarry/Foundry/Factory stage plugins. The ADR_H0005 "Source Adapters → Processing → Storage → Retrieval" language gets swept to "Acquire → Refine → Produce" verb form (registered roadmap item #2).
- Genbu reference implementations:
  - `modules/services/core/harvester/` — Email adapter source pattern
  - `modules/corpora/kmine/lode_miner/` — Chat adapter source pattern
  - `modules/corpora/kmine/rxr/` — Codebase adapter source pattern
- `sane-core` currently has **no Quarry code** — this is greenfield against the ADR_H0005 reference design.

## Open questions for the Spec-Kit run

1. Does Quarry own its own storage tables, or does it write into a shared Datamine storage layer that Foundry/Factory also read from? (ADR_H0005's Layer 3 vs. the new "Storage as cross-cutting Layer 0" framing — needs reconciliation.)
2. Where do HITL (human-in-the-loop) review queues live — Quarry's Acquire stage, Foundry's Refine stage, or a shared Datamine review queue?
3. How does Quarry surface its work-area UI (Sources / Queue / Library / Graph) given the substrate-widget + plugin-registered-widgets pattern locked in D14?
4. ~~What's the relationship between harvester and Quarry's email adapter?~~ Settled: harvester was retired; see [`docs/Harvester_Carryover.md`](./docs/Harvester_Carryover.md).
5. Manifest shape for adapter declaration (`sane-plugin.json` field set) — pending S0004.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap (the first plugin to ship after `plugins/theming/` per the queued roadmap item #5). References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
