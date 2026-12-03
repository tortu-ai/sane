<!--
Sync Impact Report
==================
Version change: (template, unversioned) → 1.0.0
Modified principles: n/a (initial ratification)
Added sections:
  - Core Principles (I–III)
  - Plugin Architecture
  - Development Workflow & Quality Gates
  - Governance
Removed sections: none (template placeholders replaced)
Source: derived from Sane Portfolio Constitution + sane-plugins monorepo conventions
-->

# Ledger Constitution

The constitution for `plugins/ledger/` — a personal financial accounting plugin (the eventual QuickBooks alternative per triage D16), providing Sane-native personal/small-business bookkeeping inside the operator's own data perimeter. Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Immutable Transactions, Corrections-As-New-Entries, Per-Tenant Audit Trail

Every posted transaction MUST be immutable. Corrections MUST be implemented as new offsetting transactions (reversal + replacement) — NEVER as in-place edits to historical entries. The plugin MUST maintain a complete, append-only audit trail per tenant: who, when, what, why, source artifact reference. Drafts (pre-posting) MAY be edited freely; the immutability bar is the posting boundary. Soft-delete is forbidden for posted transactions — voids are themselves auditable events.

*Rationale: financial data integrity is the entire value proposition of a ledger. Any plugin behavior that permits silent historical mutation is indistinguishable from fraud — the trust contract with the operator (and their accountant, auditor, or tax authority) demands immutability.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `companion` (opt-in alongside core)
**Socket(s) fulfilled**: n/a — companion plugin; self-contained ledger app surface
**Capability + target adapters pattern**: partial — capability: double-entry bookkeeping; potential future targets: bank-feed importers, OFX/QFX parsers, tax-export adapters
**Hub-install-only**: no
**Local-first applies**: YES — financial data is highly sensitive; local-first storage is the default and cloud sync is opt-in only

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(ledger): ...`).
3. **CI gates**: lint + format + tests per the plugin's chosen test framework. Security audit on dependencies.
4. **Versioning**: SemVer at the plugin level. Plugin versions are independent of the sane-plugins monorepo version (no monorepo version).
5. **Documentation**: README.md is the canonical pre-spec reference. Once `/specify` runs, the spec lives under `.specify/specs/`.

## Governance

- This constitution is binding from ratification forward.
- Amendments require: a written rationale, a Doug Daulton approval, and an updated version number per SemVer.
- Plugin-only decisions can be made within this folder with a documented rationale.
- Decisions that affect the plugin's manifest contract, its socket-fulfillment claims, or its capability-+-target shape require an explicit S-series ADR in `sane-dev/adr/`.
- All PRs and reviews verify compliance with this constitution AND the Sane Portfolio Constitution baseline.

**Version**: 1.0.0 | **Ratified**: 2026-06-12 | **Last Amended**: 2026-06-12
