# Feature Specification: sane-base CLI v0.1.0 (init / upgrade / doctor)

**Feature Branch**: `001-sane-base-cli`

**Created**: 2026-07-03

**Status**: Draft

**Input**: User description: "Implement sane-base v0.1.0, the scaffolding CLI for the
Sane substrate, per ADR_S0002 (Accepted 2026-07-03): a pipx-installable CLI with three
subcommands — `init` (scaffold a canonical Sane app pinned to a sane-core release,
reaching hello-world boot, all-or-nothing), `upgrade` (flag + verify phases of the
S0001 upgrade procedure, never auto-bumping the pin), and `doctor` (app health checks,
CI-usable). `dev-server` and `sync-migrations` are deferred to v0.2.0."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Scaffold a new Sane app (Priority: P1)

An operator who has installed sane-base on their machine runs `sane-base init <app>`,
answers exactly two questions — the app prefix (e.g., `demo`, `cf`) and the production
hostname (e.g., `demo.example.com`) — and walks away with a complete, working Sane app in
the target directory: backend + frontend + config + tests + deploy + scripts + docs +
spec-kit baseline, pinned to a specific sane-core release, with dependencies installed
and a verified "hello world" boot (backend health answers OK; frontend renders a
landing page acknowledging the app prefix). If anything goes wrong at any phase, the
operator is left with an empty target directory, a clear explanation of what failed,
and instructions for retrying — never a half-written project.

**Why this priority**: `init` is the single most-leveraged command in the portfolio
(ADR_S0002). Every distribution starts here; it is the gating tool for every
subsequent distribution. The other two commands operate on apps that `init`
produces.

**Independent Test**: On a machine with the prerequisites installed, run
`sane-base init testapp`, answer the two prompts, and confirm the scaffolded app boots
to hello-world. Separately, inject a failure (e.g., cut network during dependency
install) and confirm the target directory is left empty with a non-zero exit code.

**Acceptance Scenarios**:

1. **Given** an operator with sane-base installed and an unused target directory name,
   **When** they run `sane-base init myapp` and answer the two prompts with valid
   values, **Then** the canonical project structure is created, the manifest records
   the prefix, production hostname, pinned sane-core version, scaffolding CLI version,
   and scaffold timestamp, dependencies are installed, and the hello-world check
   passes (backend health OK, frontend landing page shows the prefix).
2. **Given** a scaffold in progress, **When** any phase fails (prompt validation,
   template rendering, dependency install network error, permission denied, failed
   hello-world check), **Then** init aborts with a non-zero exit code, a formatted
   error naming the failed phase and the retry path, and the target directory is left
   empty — no partial files, no orphan virtual environments.
3. **Given** a target directory that already exists and is not empty, **When** the
   operator runs `sane-base init` against it, **Then** init refuses before prompting,
   explains the conflict, and exits non-zero without touching the directory's contents.
4. **Given** a freshly scaffolded app, **When** the operator runs `sane-base doctor`
   inside it, **Then** every check reports OK.
5. **Given** an operator running non-interactively (CI or automation), **When** they
   supply the prefix and hostname as command options, **Then** init runs without
   prompting and behaves identically.

---

### User Story 2 - Validate an app's setup (Priority: P2)

An operator (or a CI pipeline) runs `sane-base doctor` inside a Sane app to confirm
the app is well-formed: the manifest is present and valid, installed plugins are
compatible with the pinned substrate version, the dev-server pattern resolves, and the
manifest contract has not been broken by hand-edits. The output is a health table with
OK / WARN / FAIL per check plus actionable next steps; the exit code is non-zero if
anything FAILs, so CI can gate on it.

**Why this priority**: doctor closes the loop on init (proves the scaffold is intact
over time) and is the cheapest of the three commands to keep green in CI. It requires
only the manifest machinery, not the network or scratch environments.

**Independent Test**: Run doctor in a valid scaffolded app (all OK, exit 0); then
corrupt the manifest (remove a required field) and run again (FAIL row with
remediation, non-zero exit).

**Acceptance Scenarios**:

1. **Given** a healthy scaffolded app, **When** the operator runs `sane-base doctor`,
   **Then** all checks report OK and the exit code is zero.
2. **Given** an app whose manifest is missing a required field or holds a value that
   does not parse as a semantic version, **When** doctor runs, **Then** the manifest
   check reports FAIL with a message naming the field and how to fix it, and the exit
   code is non-zero.
3. **Given** an app with an installed plugin whose declared substrate compatibility
   range excludes the app's pinned sane-core version, **When** doctor runs, **Then**
   the plugin-compatibility check reports FAIL naming the plugin and both versions.
4. **Given** a machine where `<prefix>.localhost` does not resolve to the loopback
   address, **When** doctor runs, **Then** the dev-server check reports the failure
   and prints the exact hosts-file lines needed to fix it.
5. **Given** doctor is run in a directory that is not a Sane app (no manifest
   anywhere up the tree), **Then** doctor exits non-zero with a message explaining
   that no Sane app was found.

---

### User Story 3 - See what a substrate upgrade would bring (Priority: P3)

An operator runs `sane-base upgrade --check` inside an app to learn whether a newer
sane-core release exists than the one their app pins, and what changed: a formatted
CHANGELOG delta listing each newer release's sections, with BREAKING and SECURITY
entries emphasized. Nothing is modified. If the release feed is unreachable, the
command degrades gracefully (states it could not check, exits without error) — the
flag phase is best-effort by design.

**Why this priority**: the flag phase is a one-liner operators can wire into a weekly
cron; it is the entry point of the S0001 upgrade procedure and much cheaper to deliver
than verify.

**Independent Test**: With a stubbed release feed advertising a newer version, run
`upgrade --check` and confirm the delta renders with BREAKING/SECURITY emphasis and
the manifest file is byte-identical before and after. Repeat with the feed
unreachable and confirm graceful degradation.

**Acceptance Scenarios**:

1. **Given** an app pinned to sane-core 0.1.0 and a published 0.2.0 release whose
   changelog includes a BREAKING entry, **When** the operator runs
   `sane-base upgrade --check`, **Then** the output names 0.2.0 as available, renders
   the changelog sections since 0.1.0, and visually emphasizes the BREAKING entry —
   and the manifest is not modified.
2. **Given** an app pinned to the latest published release, **When** the operator runs
   `upgrade --check`, **Then** the output states the pin is current.
3. **Given** no network connectivity (or a rate-limited/unavailable release feed),
   **When** the operator runs `upgrade --check`, **Then** the command reports that the
   check could not be completed and why, exits without an error status, and modifies
   nothing.
4. **Given** a release whose changelog includes a SECURITY entry, **When**
   `upgrade --check` runs, **Then** the SECURITY entry is emphasized with priority
   treatment distinct from ordinary changes.

---

### User Story 4 - Verify an upgrade before adopting it (Priority: P4)

An operator runs `sane-base upgrade` (no flags) inside an app to execute the verify
phase of flag → verify → fix → adopt: the CLI prepares an isolated scratch environment
with the candidate sane-core version, runs the substrate's test suite and the app's
own test suite against it, and writes a timestamped verify report into the app
(`.sane/verify-reports/`) capturing pass/fail by suite, any new substrate migrations
and their applicability to the app's schema snapshot, and a recommended next step —
fix actions if anything failed, adopt instructions if everything passed. The manifest
pin is never changed by this command; adoption remains a deliberate human edit +
commit.

**Why this priority**: verify is the heaviest command (isolated environments, test
orchestration) and depends on published sane-core releases to verify against; it
completes the MVP but is not needed to scaffold the first distribution.

**Independent Test**: Against a fixture app and a stubbed candidate release, run
`sane-base upgrade` and confirm a verify report is produced with the required
sections for both a passing and a failing candidate — and that the manifest pin is
unchanged in both cases.

**Acceptance Scenarios**:

1. **Given** an app pinned to an older sane-core with a newer release available,
   **When** the operator runs `sane-base upgrade` and all suites pass, **Then** a
   verify report is written under `.sane/verify-reports/` recommending adoption and
   spelling out the manual pin-bump step, and the manifest is unchanged.
2. **Given** the same setup but the app's tests fail against the candidate, **Then**
   the verify report captures which suites/tests failed and recommends fix actions,
   the command exits with a status distinguishing "verify found failures" from
   "verify could not run", and the manifest is unchanged.
3. **Given** a repeat verify against the same candidate version, **When** the operator
   runs `sane-base upgrade` again, **Then** the previously prepared scratch
   environment for that version is reused rather than rebuilt.
4. **Given** the candidate release cannot be fetched or the scratch environment cannot
   be prepared, **Then** the command exits with an infrastructure-failure status and a
   message explaining what to do; no report claiming test results is written.

---

### Edge Cases

- Operator interrupts init (Ctrl-C) mid-phase → treated as a phase failure: cleanup
  runs, target directory left empty, non-zero exit. If cleanup itself is interrupted
  and residue remains, the next `init` against that directory detects the residue and
  instructs the operator to remove the directory before retrying (ADR_S0002 accepted
  mitigation).
- App prefix fails validation (uppercase, spaces, leading digit, reserved word, too
  long) → re-prompt interactively with the rule stated; in non-interactive mode, exit
  non-zero before any filesystem writes.
- Production hostname fails validation (not a plausible DNS hostname) → same handling
  as prefix.
- Required external tooling (backend package manager, frontend package manager) is
  missing from PATH → init fails at the preflight phase, before writing anything,
  naming the missing tool and how to install it.
- `upgrade` or `doctor` invoked outside any Sane app → non-zero exit, "no Sane app
  found" message (manifest discovery walks up from the current directory).
- Manifest present but hand-edited into invalidity → `upgrade` refuses to run and
  points at `doctor`; `doctor` reports the specific schema violation.
- Pinned version is newer than the latest published release (development state) →
  `upgrade --check` reports the pin as ahead of the feed, treats it as current.
- Release feed is reachable but the release lacks a parseable changelog → the delta
  says so and lists only version metadata; still best-effort, still no error exit.
- Two `init` runs targeting the same directory concurrently → the second detects the
  first's residency and refuses.
- Cached scratch environment is corrupt (interrupted earlier run) → verify detects,
  discards, and rebuilds it rather than reporting phantom failures.
- Plugin installed without a readable plugin manifest → doctor reports WARN (cannot
  evaluate compatibility) rather than FAIL, with remediation.

## Requirements *(mandatory)*

### Functional Requirements

**Cross-cutting**

- **FR-001**: The CLI MUST be installable as a single isolated user-level tool
  producing a `sane-base` executable, and MUST run on Python 3.11+ environments
  (ADR_S0002 §2).
- **FR-002**: The CLI MUST NOT import or otherwise take a runtime dependency on
  sane-core; it generates code that depends on sane-core but never loads substrate
  modules itself (ADR_S0002 §2).
- **FR-003**: No CLI command may ever modify the app's `sane_core_version` pin — not
  `upgrade`, not `doctor`, not on a clean verify, not for security patches. Adoption
  is a human edit + commit (ADR_S0001 §2).
- **FR-004**: The CLI MUST report its own version via `sane-base --version`, and every
  command MUST exit non-zero on failure with an actionable, formatted error message.
- **FR-005**: `upgrade` and `doctor` MUST locate the enclosing Sane app by discovering
  the manifest from the current working directory upward, and MUST fail with a clear
  message when none is found.

**init**

- **FR-006**: `sane-base init <app>` MUST collect exactly two inputs at v0.1.0 — app
  prefix and production hostname — via interactive prompts, with equivalent
  non-interactive command options for automation (ADR_S0002 §5). No other prompts.
- **FR-007**: The prefix MUST be validated (lowercase ASCII letters and digits,
  starting with a letter, 2–20 characters) before any filesystem writes; the
  production hostname MUST be validated as a plausible DNS hostname.
- **FR-008**: init MUST lay down the canonical project structure of ADR_S0002 §3:
  `backend/` (app shell, migrations snapshot, tests, project manifest), `frontend/`
  (app shell, components, package manifest), `config/`, `deploy/`, `scripts/`,
  `docs/`, `.specify/`, `CHANGELOG.md`, `README.md`, `LICENSE`.
- **FR-009**: init MUST write the `[tool.sane]` manifest into the scaffolded backend's
  `pyproject.toml` containing exactly the v0.1.0 fields: `sane_core_version` (SemVer
  pin), `app_prefix`, `production_hostname`, `sane_base_version` (provenance),
  `scaffolded_at` (ISO 8601 timestamp) — per ADR_S0002 §1.
- **FR-010**: init MUST snapshot the pinned sane-core release's foundational Alembic
  migrations into the scaffolded app's own migrations chain (the A+C hybrid's
  init-time snapshot, ADR_S0001 §3).
- **FR-011**: init MUST configure the dev-server pattern so the app serves at
  `<prefix>.localhost` in development, per `sane-dev/specs/dev-server-config.md`
  (HTTPS via locally trusted certificate when available, HTTP fallback otherwise).
- **FR-012**: init MUST install dependencies for both halves of the app (backend and
  frontend) using the stack's standard package managers.
- **FR-013**: init MUST verify hello-world before declaring success: the scaffolded
  backend's health endpoint returns HTTP 200 and the scaffolded frontend serves a
  landing page acknowledging the app prefix.
- **FR-014**: Partial scaffolds are forbidden. On any phase failure (validation,
  preflight, rendering, install, hello-world), init MUST abort cleanly: target
  directory left empty, no half-written files, no orphan virtual environments,
  non-zero exit, error naming the failed phase and the retry path (ADR_S0002 §3).
- **FR-015**: init MUST refuse to scaffold into an existing non-empty directory,
  before prompting and without modifying it.
- **FR-016**: The scaffolded app MUST include Apache 2.0 `LICENSE` and `NOTICE` files
  by default (operator may swap the license for their distribution afterwards)
  (ADR_S0001 §4, ADR_S0002 §3).
- **FR-017**: The scaffolded app MUST include the Spec-Kit baseline in `.specify/`:
  the Sane Portfolio Constitution installed at `.specify/memory/constitution.md`
  (mandatory, constitution Principle V) plus the template set and extensions config
  (recommended scaffolding).
- **FR-018**: init MUST initialize a git repository in the scaffolded app with a
  Sane-stack-tailored `.gitignore` and a starter commit (sane-base README init flow,
  step 7). Failure to do so (e.g., git absent) is a phase failure per FR-014.
- **FR-019**: The scaffolded app MUST substitute the operator's prefix and production
  hostname wherever the templates require them (env-var prefix, dev hostname, OAuth
  redirect and CORS defaults, deploy configuration, brand strings, landing page).

**upgrade**

- **FR-020**: `sane-base upgrade --check` MUST query the substrate's published release
  feed, compare the latest release to the manifest pin, and print a formatted
  CHANGELOG delta — new version, sections since the pinned version, with BREAKING and
  SECURITY entries emphasized. It MUST NOT mutate anything (ADR_S0002 §3).
- **FR-021**: `upgrade --check` MUST degrade gracefully when the release feed is
  unreachable or unusable: report the reason, exit without an error status, mutate
  nothing (flag phase is best-effort, ADR_S0001 §2 / ADR_S0002 Consequences).
- **FR-022**: `sane-base upgrade` MUST run the verify phase: prepare an isolated
  scratch environment containing the candidate sane-core version, run the substrate
  test suite and the app's own test suite against it, and collect results
  (ADR_S0001 §2, ADR_S0002 §3).
- **FR-023**: Verify MUST produce a report at `.sane/verify-reports/<timestamp>.md`
  capturing: run metadata (app, pinned version, candidate version, timestamp),
  pass/fail by suite, any new substrate migrations introduced and their applicability
  to the app's schema snapshot, and a recommended next step (fix actions on failure,
  adopt instructions on success).
- **FR-024**: Verify MUST distinguish three outcomes in its exit status: verify clean,
  verify found failures, and verify could not run (infrastructure failure). Only the
  first two produce a report.
- **FR-025**: Scratch environments MUST be cached keyed on substrate version and
  reused across verify runs; corrupt caches are detected and rebuilt (ADR_S0002
  Consequences).

**doctor**

- **FR-026**: `sane-base doctor` MUST run these checks at v0.1.0 (ADR_S0002 §3):
  (a) manifest present and schema-valid — required keys present, types correct,
  version strings parse as SemVer; (b) plugin compatibility — every installed
  plugin's declared substrate compatibility range includes the pinned
  `sane_core_version`; (c) dev-server config matches the expected pattern —
  `<prefix>.localhost` resolves to loopback, with exact hosts-file remediation lines
  when it does not; (d) manifest contract intact — no fields removed or renamed
  relative to the schema of the sane-base version that scaffolded the app.
- **FR-027**: doctor output MUST be a health table with OK / WARN / FAIL per check
  plus actionable next steps for every non-OK row.
- **FR-028**: doctor MUST exit non-zero if any check FAILs (WARNs alone exit zero), so
  CI can gate on it (ADR_S0002 §3).

### Key Entities

- **Sane Manifest**: the `[tool.sane]` section of a scaffolded app's backend project
  file; the app's single source of truth for substrate pin, identity (prefix,
  production hostname), and scaffold provenance (CLI version, timestamp). Written once
  by init; read by upgrade and doctor; mutated only by humans.
- **Scaffold Template Set**: the versioned collection of file templates packaged
  inside sane-base from which init renders the canonical app — including the Spec-Kit
  baseline and the Portfolio Constitution copy.
- **Scaffold Transaction**: the all-or-nothing execution of init's phases (validate →
  preflight → render → git init → install → hello-world), whose failure at any point
  restores the target directory to empty.
- **Release Delta**: the comparison between the manifest pin and the substrate's
  published releases — newer versions plus their changelog sections, with
  BREAKING/SECURITY classification.
- **Verify Report**: the timestamped record of a verify run — metadata, per-suite
  results, migration applicability, recommendation. Stored in the app under
  `.sane/verify-reports/`.
- **Doctor Check / Check Result**: a registered validation with an identifier,
  description, severity outcome (OK / WARN / FAIL), and remediation text; the doctor
  command is the ordered execution of the registry.
- **Scratch Environment**: an isolated, cached-per-substrate-version workspace in
  which verify installs the candidate substrate and runs test suites without touching
  the app's own environment.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator on a prepared machine goes from `sane-base init` to a
  verified hello-world app by answering exactly 2 questions, in under 10 minutes
  end-to-end.
- **SC-002**: 100% of injected failure modes across every init phase (validation,
  preflight, render, install, hello-world) leave the target directory empty and exit
  non-zero — zero partial scaffolds in the test matrix.
- **SC-003**: A freshly scaffolded app passes `sane-base doctor` with all checks OK,
  immediately after init, with no manual steps.
- **SC-004**: Across the entire automated test suite, zero commands other than init
  ever write to the manifest; the pin value is byte-identical before/after every
  upgrade and doctor invocation.
- **SC-005**: `upgrade --check` completes in under 10 seconds online, and offline runs
  finish without an error exit while clearly stating the check did not complete.
- **SC-006**: `doctor` completes in under 5 seconds on a healthy app, and its exit
  code correctly gates CI in both the all-OK and any-FAIL cases.
- **SC-007**: Verify produces a report containing all four required sections for both
  a passing and a failing candidate; repeat runs against the same candidate reuse the
  cached scratch environment (measurably faster second run).
- **SC-008**: The scaffolded app's manifest round-trips: reading it back yields
  exactly the five v0.1.0 fields with valid types, and its `sane_base_version` equals
  the installed CLI version.

## Assumptions

- Operators have the stack's prerequisite tooling installed (Python 3.11+, the
  backend package manager, Node + the frontend package manager, git); init verifies
  their presence in a preflight phase rather than installing them.
- The pinned sane-core version at scaffold time is the latest published sane-core
  release known to the installed sane-base (the template set is versioned with the
  CLI); scaffolding against an arbitrary older substrate version is out of scope for
  v0.1.0.
- GitHub Releases is the substrate's release feed at v0.1.0 (S0001 Neutral
  consequence: canonical release mechanism pre-PyPI); the release-feed integration is
  isolated so the source can change without touching command behavior.
- The hello-world verification boots the scaffolded services transiently on local
  ephemeral ports; it does not require the dev-server HTTPS certificate to exist
  (certificate provisioning is best-effort with HTTP fallback per the dev-server
  spec, and `doctor` surfaces certificate gaps).
- Plugin compatibility checking at v0.1.0 reads installed plugins' declared
  compatibility ranges as specified in ADR_S0002 §3; with no plugins installed the
  check passes trivially (plugin selection at init is deferred to v0.2.0+).
- `dev-server` and `sync-migrations` subcommands are out of scope (deferred to
  v0.2.0, ADR_S0002 §4); the security-advisory doctor check is roadmap (v0.2.0+).
- License choice prompts, plugin pickers, AI-provider presets, and CI workflow
  generation are explicitly deferred (ADR_S0002 §5, Neutral consequences).
- The scaffolded app's own CI workflow files are not generated at v0.1.0; operators
  copy CI from an existing distribution (ADR_S0002 Neutral consequence).
