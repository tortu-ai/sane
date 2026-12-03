# ledger

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/ledger/` is a **personal financial accounting plugin** locked in by triage decision D16. The stated intent: "eventually a QuickBooks alternative" — a Sane-native personal/small-business bookkeeping tool that lives inside the operator's own data perimeter instead of a third-party SaaS. D16 overrode the original DEFER recommendation precisely because the QuickBooks-alternative framing makes the scope concrete.

This is greenfield. There's no existing sane-core ledger module — only a frontend-only placeholder page (`sane-core/frontend/app/(app)/ledger`, never wired to a backend) that surfaced as part of the deconflation assessment.

## What it does

(Placeholder scope — to be confirmed during `/specify`.)

- **Accounts** — chart of accounts (assets, liabilities, equity, income, expenses), configurable structure
- **Transactions** — double-entry bookkeeping (debit / credit), categorization, reconciliation
- **Imports** — bank transaction imports (CSV, OFX, QIF; future: bank-API direct via `plugins/oauth-connect/` Plaid-style adapter)
- **Receipts** — ingest receipts via `plugins/quarry/`'s email/file adapters; auto-extract amount + vendor + date via `plugins/foundry/`'s metadata extraction
- **Reports** — P&L, balance sheet, cash flow, tax-prep exports (consumed via `plugins/factory/`'s producer pattern)
- **Multi-entity** — handle multiple businesses + personal in one ledger (an owner with several businesses needs this)

## Architecture

**Socket**: none directly (opt-in)
**Auto-install**: no — opt-in (financial accounting is opinionated; not every Sane app needs it)
**Hub-install-only**: no — runs anywhere; one ledger per app deployment is a likely default

```
ledger/
├── models/
│   ├── account.py
│   ├── transaction.py
│   └── ...
├── services/
│   ├── reconcile.py
│   ├── import.py          # CSV/OFX/QIF parsing
│   └── report.py
├── sane-plugin.json
├── ui/                    # /ledger UI
└── README.md
```

Ledger consumes from multiple sockets:
- `plugins/quarry/` — acquire receipts from email + file sources
- `plugins/foundry/` — extract amount + vendor + date from receipts (rule-based + LLM-assisted via `plugins/lumen/`)
- `plugins/factory/` — produce reports + tax-prep exports
- `plugins/oauth-connect/` — future bank-API connectors (Plaid, Teller, etc.)

## Source references

- `sane-core/frontend/app/(app)/ledger/` — frontend-only placeholder page (no backend, never wired). Currently a planning artifact only.
- Triage decision **D16** — "PLUGIN — Ledger extracts (overriding my DEFER — your QuickBooks intent makes it concrete enough)."
- No existing backend code — fully greenfield against the QuickBooks-alternative intent.

## Open questions for the Spec-Kit run

1. Single-entity vs. multi-entity model from day one? (Owners with several businesses suggest multi-entity is the right default.)
2. Double-entry strict vs. simplified single-entry plus categorization?
3. Currency support — single, multi, with FX revaluation?
4. Bank-import strategy — file-upload only (CSV/OFX) for v1, or attempt bank-API integration via `plugins/oauth-connect/` Plaid-style adapter sooner?
5. Tax-prep export shape — IRS-friendly categorized exports, TurboTax-importable, or both?
6. Reconciliation UX — does ledger ship its own bank-statement-vs-book reconciliation flow, or defer to a future "reconciler" plugin?
7. Receipts reach ledger through Quarry's email adapter and Foundry's extraction (harvester was retired; see `plugins/quarry/docs/Harvester_Carryover.md`).

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
