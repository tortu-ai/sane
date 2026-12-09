<!--
Sync Impact Report
==================
Rename 2026-12-02 (v1.4.0, unchanged): sane-base is now sane-cli (command
`sane`, folder cli/ of tortu-community/sane; charter file is now
charter/sane-cli-definition.yaml). Names only: no principle text changed, so
the version stays 1.4.0. Entries below keep the names they were written with.

Amendment 2026-07-12 (v1.3.0 → 1.4.0, canon re-derivation, Bridge tortu-brain/14):
Version change: 1.3.0 → 1.4.0 (MINOR — canon pin advanced, no principle text changed)
Canon pin: tortu-brain core-constitution.md v2.4.0 -> v2.10.1 (charter/sane-base-definition.yaml
  -> derived_from), per Doug's ruling on Bridge tortu-brain/14 (canon-drift, rederive-wave) --
  root cause was canon-side (P100-104 landed as five ad hoc bumps instead of one coordinated
  batch); this wave is the coordinated re-derive that should have followed each bump.
Upstream deltas absorbed (v2.4.0 -> v2.10.1): P97 (three-metric observability), P98
  (agent-repo ownership -- owner_agent now declared in charter/sane-base-definition.yaml),
  P99 (Waterfall Gate, compatible with Principle II's tests-are-DoD discipline below), P80
  replacement (converges with, does not conflict with, this portfolio's ADR_S0014 comms
  deviation), P100 (external-contribution AI-disclosure, N/A today), P101 (decisions route
  through review engine), P102 (default-deny cloud writes), P103 (persistent one-off
  scripts), P104 (deletion decision tickets), and the v2.10.1 Batching-discipline note.
Modified principles: none (pin + Sync Impact only).

Version change: 1.2.0 → 1.3.0
Canon re-point (2026-07-04, review set sane-dev/2): the upstream declaration moves
  from Development_Principles_v1.1 (brain) to the Tortu Root Constitution
  (tortu-brain core-constitution.md), pinned v2.2.0 via the new
  charter/sane-base-definition.yaml → derived_from. Principle numbers cited below
  (canon #60, #81/#82) are stable across the migration. The Sane Portfolio
  Constitution remains the predecessor reference.
Companion file added: charter/sane-base-definition.yaml (machine-actionable
  variables; validated against tortu-brain core-definition.yaml schema 2.0).
Recorded deviation (portfolio-wide): canon #53/#80 mandate the tortu-dev-hub
  private GitHub-Issues comms bus; superseded for the Sane portfolio by ADR_S0014 —
  Comms Engine as Private Record (Accepted 2026-07-03). Recorded in the definition
  file and in the sane-core constitution v1.1.0.
Scaffold surface: the packaged template
  (src/sane_base/templates/speckit/memory/constitution.md) now declares generic
  derivation from the tortu-brain canon pinned per the scaffolded app's own
  charter/<app>-definition.yaml, and the app template scaffolds that definition
  stub; golden fixtures re-baked (tests/golden/fixtures/demo-app/).
Modified principles: none (reference re-point only; no principle semantics changed).

Prior Sync Impact (v1.1.0 → 1.2.0):
Version change: 1.1.0 → 1.2.0
Ratification of upstream: this constitution is now declared a downstream instance of
  Development_Principles_v1.1 (brain canon, ratified 2026-07-01), mirroring the
  sane-core constitution v1.1.0 amendment (2026-07-01) and the sane-plugins plugin
  constitutions. The Sane Portfolio Constitution remains the predecessor reference.
Modified principles:
  - I. Scaffolding Integrity Is Sacred — S0002 references resolved from "forthcoming"
    to Accepted (2026-07-03); atomic-abort language tightened to match S0002's
    partial-scaffold prohibition (empty target directory, no orphan venvs).
  - III. Manifest Contract Immutability — manifest format is now SETTLED:
    `[tool.sane]` in pyproject.toml per ADR_S0002 (Accepted 2026-07-03); the
    "or sane.toml" alternative is removed. Pin discipline added: sane-base never
    auto-bumps `sane_core_version`, including for security patches (S0001 §2).
Added sections:
  - VI. Substrate Independence (No Runtime Dependency on sane-core) — from S0002 §2.
  - Compliance & Release Certification note under Development Workflow (brain #81/#82,
    inherits sane-core's declared baseline).
Removed sections: none
Templates:
  - .specify/templates/plan-template.md ✅ compatible (Constitution Check gate reads
    this file)
  - .specify/templates/spec-template.md ✅ compatible
  - .specify/templates/tasks-template.md ✅ compatible
Follow-up TODOs:
  - License line in sane-base README still reads "MIT (pending)" — update to
    Apache-2.0 with LICENSE + NOTICE files per ADR_S0001 §4 (tasked in 001-sane-base-cli).
Prior versions:
  - 1.1.0 (2026-06-17): Principle V narrowed — constitutional inheritance MUST,
    Spec-Kit templates SHOULD, /speckit tooling optional.
  - 1.0.0 (2026-06-12): initial ratification.
-->

# sane-cli Constitution

The constitution for `sane-cli` — the scaffolding CLI for Sane-based apps.

**This constitution is a downstream instance of the Tortu Root Constitution**
(`core-constitution.md` in the tortu-brain repo, the single upstream source of truth,
pinned by exact tag in `charter/sane-cli-definition.yaml → derived_from`). It inherits
the canon as its binding baseline and adds only the CLI-specific constraints below. For
all machine-actionable project variables, `charter/sane-cli-definition.yaml` is the
authoritative and sacrosanct source (validated against tortu-brain's
`core-definition.yaml`); this document is narrative and defers to it. The
[Sane Portfolio Constitution](https://github.com/Tortu-Sane/sane-dev/blob/main/_research/Sane_Portfolio_Constitution_260612.md)
is its predecessor reference and remains binding where the canon is silent. Where
sane-cli deviates from the canon, it does so explicitly here or via an ADR — never by
silent omission or fork (canon Governance clause).

## Core Principles

### I. Scaffolding Integrity Is Sacred

`sane init <app>` produces a working Sane-based app on the first run. The init
flow MUST: ask the operator for app prefix + production hostname (the only two prompts
at v0.1.0, per ADR_S0002 §5), lay down the canonical project structure (backend +
frontend + config + tests + deploy + scripts + docs + `.specify/`), write the
`[tool.sane]` manifest pinning `sane-core` at a specific release, snapshot the
foundational Alembic migrations (A+C hybrid, per ADR_S0001 §3), configure the
dev-server pattern (`<prefix>.localhost`), install dependencies, and reach a
"hello world" boot — backend health endpoint returns 200 and the frontend renders a
landing page acknowledging the app prefix.

**Partial scaffolds are forbidden** (ADR_S0002 §3). If any phase fails, init aborts
cleanly: empty target directory left behind, no half-written files, no orphan venvs,
non-zero exit code, and a rich-formatted error explaining what failed and how to retry.

*Rationale: distributions trust sane-cli. A flaky scaffolder undermines the
substrate→distribution discipline before any product code is written.*

### II. Tests Are the Definition of Done (Non-Negotiable)

Every CLI subcommand ships with tests. Coverage floor: 80%+ on all sane-cli modules;
100% on the manifest-writing path (malformed manifests break every downstream
consumer). CI MUST pass lint + format + full test suite before merge. Agents
self-verify against acceptance criteria before handoff — the human dials in design,
never hunts bugs (canon #60). A subcommand without tests is not done.

*Rationale: sane-cli is a small CLI but its outputs propagate across the entire Sane
portfolio. A bug in `init` is a bug in every app initialized after that version.*

### III. Manifest Contract Immutability

The manifest sane-cli writes is the `[tool.sane]` section of the scaffolded app's
`pyproject.toml` (**settled** — ADR_S0002 §1, Accepted 2026-07-03; there is no separate
`sane.toml`). It is a contract. Once shipped in v1.0.0, breaking schema changes require
a major version bump AND a migration tool. Additive changes (new optional fields,
new `[tool.sane.*]` subsections) are allowed in minor versions. Field deletions or
semantic changes are MAJOR.

sane-cli NEVER mutates the `sane_core_version` pin. Not on `upgrade`, not on a clean
verify, not for security patches. Adoption is a human edit + commit (ADR_S0001 §2,
Constitution §X.3).

*Rationale: distributions encode the manifest contract into their CI, their deploys,
and their secondary tooling. Breaking it silently breaks the portfolio; auto-bumping
the pin silently converts a deliberate adoption event into an accident.*

### IV. Dev-Server Pattern Consistency

Every Sane-based app uses the same dev-server pattern: served at
`https://<prefix>.localhost` (mkcert HTTPS with graceful HTTP fallback), per
`sane-dev/specs/dev-server-config.md`. The pattern is part of sane-cli's scaffolded
output; `sane doctor` verifies it. Deviations are NOT permitted in the canonical
scaffold; distributions that need a different dev pattern document the deviation in
their own repo.

*Rationale: consistent dev URLs across the portfolio mean operators recognize what's
running, cookies/sessions stay scoped per-app, and tooling can assume the pattern.*

### V. Portfolio Constitution Inheritance Is sane-cli's Mandate

`sane init` MUST install the Sane Portfolio Constitution into every new app's
`.specify/memory/constitution.md`. This is the load-bearing mechanism for portfolio
inheritance — distributions inherit the constitutional principles by default and
cannot drift through omission. Removing or weakening the inherited constitution is
forbidden; distributions may only extend it with overlay principles.

`sane init` SHOULD additionally install reference scaffolding — the Spec-Kit
template set and `extensions.yml` — into the new app's `.specify/`. These are tooling
support, not constitutional requirements; distributions may customize, replace, or
discard them. The `/speckit-*` workflow itself is a tooling choice, not a
constitutional commitment (v1.1.0 amendment, preserved).

*Rationale: constitutional inheritance is mandatory; template scaffolding is
recommended; the specific toolchain is optional. The boundaries stay explicit.*

### VI. Substrate Independence (No Runtime Dependency on sane-core)

sane-cli has **no runtime dependency on sane-core** (ADR_S0002 §2). It
generates app code that depends on sane-core; it never imports substrate modules. A
developer can install sane-cli before any Sane app exists, and a sane-core release
never forces a sane-cli re-install. Adding a sane-core import to the CLI is a
constitutional violation, not a refactor.

*Rationale: the scaffolder must exist before the thing it scaffolds. Coupling the CLI
to the substrate runtime couples release cadences that ADR_S0002 deliberately decoupled.*

## Substrate→Distribution Discipline

sane-cli is the **link** between substrate (`sane-core`) and distributions (the
products built atop it). Its scaffold output makes the
substrate→distribution boundary structural rather than aspirational:

- The scaffold pins `sane-core` by version — never copies its source.
- The scaffold writes the `[tool.sane]` manifest distributions consume to discover
  their substrate version.
- The scaffold establishes the dev-server pattern, the test harness, the lint config —
  every Sane-based app starts from the same surface.
- The scaffold ships Apache 2.0 `LICENSE` + `NOTICE` by default (ADR_S0001 §4);
  distributions may swap licenses deliberately, never accidentally.

When this constitution, the Portfolio Constitution, and the tortu-brain canon disagree
(which should never happen), the canon (pinned per
`charter/sane-cli-definition.yaml → derived_from`) wins, then the Portfolio
Constitution.

## Spec-Kit Baseline

`sane-cli` maintains a packaged scaffold template set whose `.specify/` contents
`sane init` lays down in every new app:

- **Required (Principle V)**: `memory/constitution.md` — the Portfolio Constitution
  rendered as the new app's baseline constitution. MUST be preserved in every
  scaffolded app.
- **Provided as scaffolding**: `templates/` (spec/plan/tasks/checklist/constitution
  templates) and `extensions.yml`. Distribution-discardable.

When the Portfolio Constitution updates, sane-cli updates its baseline; existing apps
inherit the change at their next `sane upgrade` cycle (flag → verify → fix →
adopt). Scaffolding updates are advisory.

## Development Workflow & Quality Gates

1. **Branch strategy**: short-lived feature branches off `main`. PRs require green CI +
   at least one approving review (or Doug's explicit bless when solo).
2. **Commit format**: `YY.MM.NN type(scope): description` per the portfolio convention.
3. **CI gates**: ruff lint + format + pytest with coverage gates per Principle II +
   security audit. Frontend gates N/A (CLI-only repo).
4. **Release pipeline**: tag `vX.Y.Z`; GitHub Actions builds wheel + sdist and attaches
   them to a GitHub Release (PyPI gates on trusted-publishing config per S0001).
   CHANGELOG.md follows Keep-a-Changelog 1.1.0 and is the source of truth for release
   notes.
5. **Versioning**: SemVer per ADR_S0001. Pre-1.0 minors may break with explicit
   CHANGELOG migration notes; post-1.0 strict.
6. **Compliance & release certification (canon #81/#82)**: sane-cli's declared
   compliance targets are recorded in `charter/sane-cli-definition.yaml →
   compliance_targets`. Layer B (streetcred: OpenSSF, CodeQL, secrets-scanning at
   release) applies to this repo; Layers A/C are declared `[none]` pending the
   portfolio rollout. No go-public event without the release-certification pipeline.
7. **Spec-driven features** flow through `/speckit-specify → plan → tasks → implement`;
   plans MUST pass the Constitution Check gate against this document before research
   begins.

## Governance

- This constitution is binding from ratification forward, and is itself a downstream
  instance of the Tortu Root Constitution (tortu-brain `core-constitution.md`, pinned
  per `charter/sane-cli-definition.yaml → derived_from`): it inherits the canon by
  default and may scope out or defer a canon element only explicitly, here or via an
  ADR — never by silent omission.
- Amendments require: a written rationale, a Doug Daulton (HPO) approval, an updated
  SemVer version, and a Sync Impact Report.
- Substrate-level decisions (those affecting the portfolio) require an S-series ADR in
  `sane-dev/adr/`. sane-cli-only decisions (CLI surface details, internal tooling) can
  be made within this repo with documented rationale.
- All PRs and reviews verify compliance with this constitution. Complexity violating
  YAGNI (Portfolio Constitution §XII) must be explicitly justified in the plan's
  Complexity Tracking table.

**Version**: 1.4.0 | **Ratified**: 2026-06-12 | **Last Amended**: 2026-12-02
