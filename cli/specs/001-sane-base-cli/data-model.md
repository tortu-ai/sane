# Data Model: sane-base CLI v0.1.0

**Feature**: 001-sane-base-cli | **Date**: 2026-07-03

sane-base has no database. Its "data model" is three durable artifacts (the manifest,
the verify report, the scratch-venv stamp) plus two in-memory registries (doctor
checks, init phases). Shapes below are contracts; internal dataclasses mirror them.

## 1. Sane Manifest — `[tool.sane]` in the app's `backend/pyproject.toml`

Written once by `init` (100% coverage floor on this path, Constitution II); read by
`upgrade` and `doctor`; mutated only by humans (adopt phase). Per ADR_S0002 §1.

| Field | Type | Required | Validation | Notes |
|---|---|---|---|---|
| `sane_core_version` | string | yes | strict SemVer 2.0.0 | the substrate pin (ADR_S0001) |
| `app_prefix` | string | yes | `^[a-z][a-z0-9]{1,19}$` | env-var prefix (uppercased), dev subdomain `<prefix>.localhost`, brand substitution |
| `production_hostname` | string | yes | RFC-1123 hostname, ≥2 labels | OAuth redirect / CORS / deploy defaults |
| `sane_base_version` | string | yes | strict SemVer 2.0.0 | CLI version that scaffolded the app (provenance) |
| `scaffolded_at` | string | yes | ISO 8601 datetime with offset | scaffold timestamp |

Example:

```toml
[tool.sane]
sane_core_version = "0.1.0"
app_prefix = "demo"
production_hostname = "demo.example.com"
sane_base_version = "0.1.0"
scaffolded_at = "2026-07-03T14:00:00-04:00"
```

**Invariants**

- Exactly these five keys at v0.1.0. Unknown keys ⇒ doctor WARN (forward compatibility:
  a newer sane-base may have added optional fields); missing/ill-typed required keys ⇒
  doctor FAIL and `upgrade` refusal.
- Future extensions are subsections (`[tool.sane.plugins]`, `[tool.sane.sockets]`,
  `[tool.sane.targets]`) — never new meanings for existing keys (Constitution III).
- Discovery rule: from CWD upward, the first directory containing
  `backend/pyproject.toml` with a `[tool.sane]` table (or `pyproject.toml` with the
  table at the same level, tolerating invocation from inside `backend/`) is the app
  root. No table found up to filesystem root ⇒ "no Sane app found" error (FR-005).
- Writes are round-trip (tomlkit): comments and formatting in the rest of
  `pyproject.toml` are preserved. `init` is the only writer in the CLI.

**Internal model**: `Manifest` frozen dataclass (five typed fields) +
`ManifestError(field, problem, remedy)` for validation failures. Loader returns
`Manifest | list[ManifestError]`; doctor renders the errors, upgrade refuses on any.

## 2. Verify Report — `.sane/verify-reports/<timestamp>.md`

Produced by `sane-base upgrade` (verify phase), FR-023. Filename:
`<UTC timestamp, YYYYMMDDTHHMMSSZ>.md`. Markdown with a YAML front-matter block so the
report is both human-readable and machine-parseable (future dashboard/CI use).

```markdown
---
schema: sane-base/verify-report/v1
app: myapp
app_prefix: myapp
pinned_version: 0.1.0
candidate_version: 0.2.0
sane_base_version: 0.1.0
started_at: 2026-07-03T18:02:11Z
finished_at: 2026-07-03T18:06:40Z
result: failures            # clean | failures
recommendation: fix         # adopt | fix
suites:
  substrate: {passed: 391, failed: 1, errors: 0, skipped: 3}
  app:       {passed: 42,  failed: 2, errors: 0, skipped: 0}
new_migrations:
  - revision: 4f2a9c1d77aa
    applies_cleanly: true
  - revision: 9b8e0d2c31fe
    applies_cleanly: false
---

# Verify Report — sane-core 0.1.0 → 0.2.0

## Summary            (result, one-paragraph plain-language outcome)
## Suite Results      (per-suite table; failing tests listed by node id with
                       captured failure summary)
## Migration Delta    (each new Alembic revision between pinned and candidate:
                       revision id, description, foundational-vs-evolving bucket,
                       whether it applies cleanly to the app's snapshotted chain)
## Recommended Next Step
   - result=clean  → adopt instructions: edit [tool.sane].sane_core_version to
                     <candidate>, commit, re-run `sane-base upgrade --check`
   - result=failures → fix guidance: failing suites/tests, pointer to
                     sane-dev/upgrades/<package>-<version>.md when it exists
```

**Invariants**

- A report is written only when verify *ran* (outcomes `clean` or `failures`).
  Infrastructure failures (candidate unfetchable, scratch venv unbuildable) produce
  no report and a distinct exit code (FR-024) — a report never lies about tests it
  didn't run.
- Reports are append-only history; verify never deletes or edits prior reports.
- `.sane/` is created on first verify; scaffold templates gitignore
  `.sane/verify-reports/` contents? **No** — reports are committable evidence for the
  adopt commit; the scaffold does NOT gitignore them (operator may prune).

**Internal model**: `VerifyReport` dataclass (metadata + `SuiteResult{name, passed,
failed, errors, skipped, failures: list[TestFailure]}` + `MigrationDelta{revision,
description, bucket, applies_cleanly}` + `recommendation`), with `render_markdown()`
and `to_frontmatter()`.

## 3. Doctor Check Registry

Ordered registry of check definitions; `doctor` executes all (never short-circuits),
renders the table, computes the exit code (FR-026..028).

**Check definition** (dataclass): `id` (stable string, kebab-case), `title`,
`explain` (one-liner shown in the table), `run(ctx) -> CheckResult`.

**CheckResult**: `status ∈ {OK, WARN, FAIL}`, `detail` (short outcome text),
`remedy` (actionable next step; required when status ≠ OK).

**CheckContext**: app root path, parsed `Manifest | list[ManifestError]`, loaded
lazily; checks must not mutate anything.

### v0.1.0 registry (execution order)

| # | id | Verifies | FAIL when | WARN when |
|---|---|---|---|---|
| 1 | `manifest-present` | `[tool.sane]` table found at app root | no manifest table found | — |
| 2 | `manifest-schema` | required keys present, types correct, `sane_core_version`/`sane_base_version` parse as SemVer, `scaffolded_at` parses ISO 8601, `app_prefix`/`production_hostname` match validation rules | any violation (each listed with field + remedy) | unknown extra keys under `[tool.sane]` |
| 3 | `manifest-contract` | no v0.1.0 field removed or renamed relative to the schema of the `sane_base_version` that scaffolded the app | a required-at-scaffold-time field is absent/renamed | manifest's `sane_base_version` is newer than the running CLI (can't fully evaluate; suggest upgrading sane-base) |
| 4 | `plugin-compat` | every installed plugin's `sane-plugin.json` declares a `sane_core_compatibility` range that includes the pinned `sane_core_version` | a plugin's range excludes the pin (plugin + range + pin named) | a plugin manifest is missing/unreadable (can't evaluate); zero plugins ⇒ OK trivially |
| 5 | `dev-server` | `<prefix>.localhost` resolves to a loopback address | resolution fails or resolves off-loopback → remedy prints exact `/etc/hosts` line (`127.0.0.1 <prefix>.localhost`) per dev-server spec | resolution OK but no HTTPS cert found at either cert location (`.dev-certs/` or `~/.sane/certs/`) → HTTP fallback active |

Checks 2–5 are skipped with FAIL propagation only if check 1 fails (no manifest ⇒
the skipped rows render as `FAIL (skipped: no manifest)`) — the table always shows
all five rows.

Exit code: any FAIL ⇒ 1; otherwise 0 (WARNs alone exit 0), per FR-028.

Roadmap (v0.2.0+, registered but not implemented at v0.1.0): `security-advisories`
(pinned substrate version vs published advisories, ADR_S0002 §3 roadmap item).

## 4. Scratch Venv Stamp — `~/.sane/venvs/sane-core-<version>/.sane-scratch.json`

Cache-integrity marker for verify environments (R4, FR-025).

```json
{
  "schema": "sane-base/scratch-stamp/v1",
  "sane_core_version": "0.2.0",
  "created_at": "2026-07-03T18:02:20Z",
  "created_by": "sane-base 0.1.0",
  "complete": true
}
```

Written with `complete: false` before install, flipped to `true` after a successful
install. On use: missing stamp, `complete: false`, or version mismatch ⇒ venv is
corrupt ⇒ delete + rebuild (spec edge case).

## 5. Init Phase Model (in-memory)

The Scaffold Transaction (spec Key Entities) is an ordered list of phases, each with
`name`, `stage ∈ {A: staged, B: guarded}`, and `run(ctx)`:

```
validate-inputs (A-pre) → preflight (A-pre) → render (A, staged+rename)
→ git-init (B) → install-backend (B) → install-frontend (B)
→ dev-server-config (B, cert best-effort) → hello-world (B)
```

Failure in A-pre: nothing written. Failure in A: staging deleted. Failure in B:
target emptied (guarded rollback, signal-aware). Every failure exits non-zero naming
the phase (FR-014); rollback semantics per research R5.

## 6. Release Delta (in-memory)

`ReleaseDelta`: `pinned` (SemVer), `latest` (SemVer | None), `status ∈ {current,
behind, ahead, unknown}`, `releases: list[Release{version, published_at, sections:
dict[str, list[str]], breaking: bool, security: bool}]` — releases newer than the
pin, ascending. `unknown` carries a `reason` (network / rate-limit / parse) for the
graceful-degradation panel (FR-021). Renderer emphasizes `BREAKING` and `SECURITY`
lines (FR-020).
