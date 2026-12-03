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

# Lumen Constitution

The constitution for `plugins/lumen/` — the default LLM provider capability plugin, owning the unified LLM call abstraction and the per-provider target adapters (local servers + cloud APIs). Inherits the [Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md) as the binding baseline; this document adds plugin-specific overlay principles.

## Core Principles

### I. Local-First by Default — Cloud is Opt-In, Always

Lumen MUST default new installations to a local LLM target (e.g., oMLX, Ollama, llama.cpp). Cloud providers (Anthropic, OpenAI, etc.) are opt-in only and MUST surface a value-prop one-liner at install/activation time so the operator sees the tradeoff (data egress, cost, latency, vendor coupling). Per triage D13, the substrate provides only the LLM socket; this plugin owns the abstraction layer AND the target adapters. No call path may bypass the local-first default — even when only cloud targets are configured, the plugin must explicitly record that as an operator choice.

*Rationale: local-first is a Sane non-negotiable. The LLM call is the single most consequential data-egress surface in a Sane app; defaulting to cloud silently would violate operator trust.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every plugin feature ships with tests. Coverage floor: 80%+ minimum. Per the Sane Portfolio Constitution Section VII, tests are mandatory; this principle inherits without weakening.

*Rationale: plugin code lands in distributions and runs in operator environments. Untested plugins erode trust in the entire default or companion role.*

### III. Manifest Contract Stability

The plugin manifest (`sane-plugin.json` or `[tool.sane.plugin]` in `pyproject.toml` — settled in S0002 ADR) is a contract. Once shipped in v1.0.0, breaking schema changes require a major version bump.

*Rationale: distributions encode plugin manifests into their setup scripts. Breaking the manifest silently breaks every distribution depending on this plugin.*

## Plugin Architecture

**Type**: `core` (fulfills sane-core socket)
**Socket(s) fulfilled**: `llm-socket` (per D13)
**Capability + target adapters pattern**: yes — capability: unified LLM call interface; targets: local providers (oMLX, Ollama, llama.cpp, LM Studio) + cloud providers (Anthropic, OpenAI, Google, etc.)
**Hub-install-only**: no
**Local-first applies**: YES — this is the canonical example of local-first; cloud targets are opt-in with explicit consent

This plugin's full architectural specification will land via the eventual `/specify` Spec-Kit run; this constitution captures the invariants that any future spec MUST respect.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main` of the sane-plugins monorepo. PRs require green CI + at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention. Scope = the plugin id (e.g., `chore(lumen): ...`).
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
