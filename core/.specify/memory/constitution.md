<!--
Sync Impact Report
==================
Amendment 2026-07-12 (v1.1.0 → 1.2.0, canon re-derivation, Bridge tortu-brain/14):
Version change: 1.1.0 → 1.2.0 (MINOR — canon pin advanced, no principle text changed)
Canon pin: tortu-brain core-constitution.md v2.4.0 -> v2.10.1 (charter/sane-core-definition.yaml
  -> derived_from), per Doug's ruling on Bridge tortu-brain/14 (canon-drift, rederive-wave).
  Root cause was canon-side (P100-104 landed as five ad hoc bumps instead of one coordinated
  batch, canon v2.10.1 note); this is the coordinated fleet re-derive that should have
  followed each bump, done once for all of them.
Upstream deltas absorbed (v2.4.0 -> v2.10.1): P97 (three-metric observability), P98
  (agent-repo ownership -- owner_agent already declared in charter/sane-core-definition.yaml,
  no change), P99 (Waterfall Gate: test -> integrate -> lock, compatible with and reinforces
  Principle I Phase-Gated Delivery below), P80 replacement (private comms engine + public
  GitHub phase) -- converges with, does not conflict with, this file's own recorded
  ADR_S0014 deviation below; P100 (AI co-authorship disclosure on external contributions,
  N/A -- sane-core does not currently submit upstream patches), P101 (decisions route
  through review/triage engine -- compatible with the existing HITL-gate discipline in
  Development Workflow below), P102 (default-deny cloud writes), P103 (persistent one-off
  scripts), P104 (deletion decision tickets), and the v2.10.1 Batching-discipline note.
Modified principles: none (no principle semantics changed; pin + Sync Impact only).
Templates: no template updates required (Constitution Check gate reads this file
  generically).

Version change: (template, unversioned) → 1.0.0
Modified principles: n/a (initial ratification)
Added sections:
  - Core Principles (I–V)
  - Security Requirements
  - Development Workflow & Quality Gates
  - Governance
Removed sections: none (template placeholders replaced)
Templates:
  - .specify/templates/plan-template.md ✅ compatible (generic Constitution Check gate reads this file)
  - .specify/templates/spec-template.md ✅ compatible (no constitution-specific constraints)
  - .specify/templates/tasks-template.md ✅ updated (removed "tests are optional" language; tests are mandatory per Principle II)
Follow-up TODOs: none

Amendment 2026-07-03 (v0.3.0 substrate rename): title de-branded ("(Helm)"
dropped); "Helm App Contract" -> "Sane App Contract" (Principle IV);
Principle III rationale re-voiced to the substrate ("Sane is an identity
provider"); ADR pointer re-pointed from helm-dev to sane-dev. No principle
semantics changed.

Amendment 2026-07-04 (v1.0.0 → 1.1.0, canon derivation):
Version change: 1.0.0 → 1.1.0 (MINOR — new Canon Derivation section)
Added sections:
  - Canon Derivation & Authority (derives from the Tortu Root Constitution,
    tortu-brain core-constitution.md, pinned v2.2.0 via
    charter/sane-core-definition.yaml → derived_from). This supersedes the
    Development_Principles_v1.1 (brain) lineage the sibling sane repos
    declared; sane-core itself never landed that declaration — this
    amendment derives directly from the tortu-brain canon. Note: the
    sane-base constitution v1.2.0 Sync Impact references a "sane-core
    constitution v1.1.0 amendment (2026-07-01, Compliance Declaration)"
    that does not exist in this file's history; this v1.1.0 is the first
    amendment past 1.0.0.
Recorded deviation:
  - Canon Principles #53/#80 mandate a private GitHub-Issues comms/audit
    bus (tortu-dev-hub). For the Sane portfolio that transport was
    superseded by ADR_S0014 — Comms Engine as Private Record (Accepted
    2026-07-03, sane-dev/adr/): the private record lives in the comms
    engine (MCP + CLI + local store), not GitHub Issues. Deviation is on
    the record here and in charter/sane-core-definition.yaml, per the
    canon's Governance clause, until the canon absorbs the pivot.
Companion file added: charter/sane-core-definition.yaml (machine-actionable
  variables; validated against tortu-brain core-definition.yaml schema 2.0).
Modified principles: none (no principle semantics changed).
Templates: no template updates required (Constitution Check gate reads this
  file generically).
-->

# SANE Core Constitution

## Canon Derivation & Authority

**This constitution is a downstream instance of the Tortu Root Constitution**
(`core-constitution.md` in the tortu-brain repo, pinned by exact tag in
`charter/sane-core-definition.yaml → derived_from`). It inherits the canon in full as
its binding baseline and records only what is specific to sane-core. Where sane-core
deviates from the canon, it does so explicitly here or via an ADR — never by silent
omission or fork (canon Governance clause). The Sane Portfolio Constitution
(`sane-dev/_research/`) remains a predecessor reference where the canon is silent.

For all machine-actionable project variables (`design_review`, `delivery`,
`autonomy_default`, compliance targets, and the rest),
**`charter/sane-core-definition.yaml` is the authoritative and sacrosanct source**
(validated against tortu-brain's `core-definition.yaml`). This document is narrative
and defers to it.

**Recorded deviation (canon #53/#80 — comms transport):** the canon mandates the
private GitHub-Issues comms/audit bus (`tortu-dev-hub`). The Sane portfolio instead
follows **ADR_S0014 — Comms Engine as Private Record** (Accepted 2026-07-03,
`sane-dev/adr/`), which superseded that transport: the private record lives in the
comms engine (MCP + CLI + local store). The journal semantics of #53/#80 — append-only,
author-tagged, timestamped, human-gated promotion, SHA-bound go-live — are inherited
unchanged; only the store differs.

## Core Principles

### I. Phase-Gated Delivery

Work proceeds in phases defined in the original build plan (historical; no longer kept in this repo). A phase is complete only when all tests
pass, Docker builds are clean, CI is green, and QAE approval is recorded. No work on a
later phase begins before the current phase closes. Phase exit criteria are written down
before the phase starts and verified, not assumed, at the end.

*Rationale: sane-core is the foundation other SANE apps scaffold from; a half-finished
layer poisons every downstream repo.*

### II. Tests Are the Definition of Done

Every feature ships with tests. Coverage floors are enforced: 100% on auth code, 80%+
minimum on all other modules. CI MUST pass `ruff check`, `ruff format`, `tsc --noEmit`,
`pnpm build`, and `pytest` with coverage before merge. A change without tests is not
done, regardless of whether it works.

*Rationale: the project's own history (Phases 1–4, 239 tests, ~100% coverage) proves
this bar is achievable; lowering it is regression, not pragmatism.*

### III. Security Baseline Is Non-Negotiable

The controls in `docs/SECURITY.md` are mandatory minimums, never trade-offs: bcrypt
rounds=12; session tokens via `secrets.token_hex(32)` in httpOnly cookies — never JWT
for local auth; Fernet-encrypted credentials with master key from env; OAuth flows use
authorization-code + PKCE + `state` and trust only verified provider emails; magic-link
tokens are single-use, 15-minute, stored only as SHA-256 hashes; secrets, tokens,
passwords, and cookie values are never logged. Any change touching auth, credentials,
session management, or public API surface REQUIRES SEC + QAE review and opens a HITL
gate before merge.

*Rationale: Sane is an identity provider for satellite apps — an auth defect here is an
auth defect everywhere.*

### IV. Contract-Driven Integration

Every Tier 1/2 connection serves the Sane App Contract: manifest, health, and auth are
required; content and analytics endpoints are capability-gated via the manifest. All
FastAPI routes return Pydantic v2 response models — no naked dicts. Errors use
`HTTPException` with `{"detail": ...}` and never leak stack traces. Breaking a published
contract requires a documented migration path for satellites.

*Rationale: satellites validate against contracts, not implementations; the contract is
the product.*

### V. Stack Discipline

The stack is fixed unless amended here: Python 3.11+ / FastAPI / Pydantic v2 /
SQLAlchemy 2.0 async / Alembic-from-first-commit, managed by uv; Next.js (App Router) /
React 19 / TypeScript strict / Tailwind 4 / shadcn/ui, managed by pnpm. UUID primary
keys and auto-updated `updated_at` on all tables. Auth is owned by the FastAPI backend —
no NextAuth/Lucia; the frontend only reads the session cookie. New dependencies or stack
substitutions require an ADR.

*Rationale: SANE's value is a known-good base; ad-hoc stack drift destroys
scaffold-ability.*

## Security Requirements

Default-on login methods for every SANE app: Google OAuth (OIDC, `openid email
profile`); Microsoft OAuth restricted to personal accounts via the Entra `consumers`
endpoint; magic link behind a pluggable `MagicLinkProvider` with Resend as the default
provider; and email+password. Apps MAY disable methods per config but MUST NOT weaken
the controls in Principle III. All methods converge on the same server-side session.
SSO JWTs for satellites are RS256 with 15-minute expiry; private keys are provisioned
outside git history, and missing keys fail production startup loudly.

## Development Workflow & Quality Gates

Work routes through the agent roster in `AGENTS.md`: COS classifies and dispatches; PMX
plans; UID specs UI; BLD implements; SEC analyzes security escalations; QAE gates
quality; OPS owns infrastructure and secrets paths; HPO (Doug Daulton) holds final
authority. Handoffs use the structured protocol (FROM/TO/TICKET/STATUS/CONTEXT_KEYS/
SUMMARY/NEXT_ACTION) with cumulative context. HITL gates open for: auth changes, schema
migrations, public API endpoint additions or removals, security-sensitive paths, and
changes >500 lines or >10 files. Retry budgets are honored (BLD: 2 attempts, then
escalate to COS with full error history). Spec-driven features flow through
`/speckit-specify → plan → tasks → implement`, and plans MUST pass the Constitution
Check gate against this document before research begins.

## Governance

This constitution supersedes ad-hoc practice. Amendments are made by editing this file
with HPO approval, a version bump, and a Sync Impact Report; dependent templates and
docs (`KICKOFF.md`, `docs/SECURITY.md`, `docs/ARCHITECTURE.md`) MUST be reconciled in
the same change. Versioning is semantic: MAJOR for principle removals or redefinitions,
MINOR for new or materially expanded principles/sections, PATCH for clarifications.
QAE verifies constitution compliance during review; violations require a justification
entry in the plan's Complexity Tracking table or the change is rejected. Significant
architecture decisions are additionally recorded as ADRs in sane-dev.

**Version**: 1.2.0 | **Ratified**: 2026-06-12 | **Last Amended**: 2026-07-12
