# Research: sane-base CLI v0.1.0

**Feature**: 001-sane-base-cli | **Date**: 2026-07-03

ADR_S0002 settled the manifest format, the implementation stack (Python 3.11+, typer +
rich, pipx), and the MVP command set. It deliberately left implementation-level
questions open. This document resolves them.

## R1 — Template engine: Jinja2 as a library (not copier / cookiecutter)

**Decision**: Render scaffold templates with **Jinja2 used directly as a library**
(`jinja2.Environment` over a packaged template tree). Files needing substitution carry
a `.j2` suffix and are rendered with a small, explicit context (`app_name`,
`app_prefix`, `production_hostname`, `env_prefix`, `sane_core_version`,
`sane_base_version`, `scaffolded_at`); everything else is copied verbatim. Path
segments may be templated via `{{app_name}}`-style directory names resolved by the
renderer. Delimiters stay Jinja defaults; frontend template files that contain
literal `{{ }}` (JSX/Next.js is largely safe, but e.g. README badges may not be) are
stored with `.j2` only when they actually need substitution, so non-`.j2` files are
never scanned for delimiters.

**Rationale**: ADR_S0002 already hints the shape ("~1500 lines of Python + Jinja
templates"). copier and cookiecutter are scaffolding *frameworks*: they own the prompt
loop, the output lifecycle, and (for copier) an update model — all surfaces sane-base
must own itself, because init's contract (exactly two typer prompts, phased execution
with atomic abort, dependency install, hello-world smoke check) doesn't fit either
framework's lifecycle, and `upgrade`/`doctor` need the same package anyway. Using
cookiecutter would embed a second prompt system and a second templating context;
copier's killer feature (template-update diffing) is explicitly *not* sane-base's
upgrade model (S0001's flag→verify→fix→adopt operates on the substrate pin, not on
re-applying templates). Jinja2 alone is one dependency, no framework inversion, and
the rendering step stays a pure function ideal for golden-file tests.

**Alternatives considered**: **cookiecutter** (rejected: owns prompting and directory
lifecycle; JSON context convention conflicts with typer prompts; post-gen hooks are a
weaker transaction model than we need); **copier** (rejected: heavier dependency,
YAML questionnaire + update machinery unused; its update model would tempt template
re-application, which S0001 deliberately avoids); **string.Template / str.format**
(rejected: no conditionals/filters; env-prefix uppercasing and hostname-derived values
want filters); **no engine, sed-style token replacement** (rejected: unauditable,
fragile against frontend files containing braces).

## R2 — Scaffold template storage: package data inside the wheel

**Decision**: The scaffold source templates live in the sane-base repo at
`src/sane_base/templates/app/` (the canonical app tree, mirroring ADR_S0002 §3's
normative shape) plus `src/sane_base/templates/speckit/` (the `.specify` baseline:
Portfolio Constitution + template set + extensions.yml). They ship **inside the wheel
as package data** and are read at runtime via `importlib.resources` (materialized with
`importlib.resources.as_file` for tree-copy operations). Hatchling's default
src-layout packaging includes them; a `force-include`/`artifacts` stanza guards
against dotfiles (`.gitignore`, `.specify/`) being dropped by build defaults —
dotfiles are stored under neutral names (e.g., `dot.gitignore`, `dot.specify/`) and
renamed at render time to make packaging and tooling (linters, git) treat them as
inert data.

Template-set versioning is implicit: the templates are versioned with the CLI itself,
and the manifest's `sane_base_version` field records which template set scaffolded the
app (provenance, per ADR_S0002 §1). The pinned `sane_core_version` the templates
target is declared in one place (`sane_base/pin.py` or equivalent constant) and bumped
per sane-base release.

**Rationale**: Offline scaffolding is a constitutional expectation (Portfolio
Constitution §II local-first; ADR_S0002 rejected the web wizard partly on offline
grounds). Bundling in the wheel means `pipx install sane-base` is the complete
install — no network fetch at init time, no template/CLI version skew, and golden-file
tests exercise exactly what ships. The `dot.`-prefix convention is the standard
workaround for packaging tools and template repos treating real dotfiles specially.

**Alternatives considered**: **separate templates repo fetched at init** (rejected:
network dependency at scaffold time, version-skew matrix, breaks offline); **git
submodule of a template repo baked at build** (rejected: build complexity without a
consumer benefit at one-template scale); **zipped template archive as a data file**
(workable, but directory-tree package data is simpler to develop against and diff in
review).

## R3 — GitHub Releases API failure handling

**Decision**: A dedicated `releases` module wraps the GitHub Releases API
(`GET /repos/Tortu-Sane/sane-core/releases`) via httpx with a **5-second timeout**,
honoring `GITHUB_TOKEN` from the environment when present (lifts the unauthenticated
60 req/hr rate limit; never required). Failure semantics differ by invocation mode,
following S0001 §2's two flag-phase paths:

- **Explicit `sane-base upgrade --check`**: failures are *reported but not fatal*.
  Network errors, timeouts, 403 rate-limits, 404s, and unparseable payloads each
  produce a rich WARN panel stating what failed and (for rate limits) that setting
  `GITHUB_TOKEN` raises the limit. **Exit code 0** — the flag phase is best-effort
  and must stay cron-safe (ADR_S0002 Neutral: "failures during upgrade --check are
  silent (per design — flag phase is best-effort, not blocking)"; we interpret
  "silent" as non-fatal-and-non-blocking: an explicit invocation that prints nothing
  would be indistinguishable from "you are current", which is worse. The
  no-error-exit guarantee is preserved).
- **Ambient startup check** (S0001: "detected at sane-base startup, best-effort"):
  literally silent on any failure — no output, no exit-code effect, hard 2-second
  budget, results cached at `~/.sane/cache/releases.json` with a 24-hour TTL so
  repeated invocations don't burn rate limit. v0.1.0 scope: the ambient check runs
  only when a command already needs release data or completes successfully inside an
  app (a one-line "newer sane-core available" hint); it never blocks.

CHANGELOG delta content comes from the release body (GitHub release notes carry the
Keep-a-Changelog section for that version, per S0001 §1's CHANGELOG discipline); if
the body is empty or unparseable, the delta lists version + date only and says the
changelog could not be parsed (spec edge case). `BREAKING`/`SECURITY` detection is a
line-classifier over Keep-a-Changelog headings (`### BREAKING`, `### Security`).

**Alternatives considered**: **fail with non-zero exit on network error** (rejected:
contradicts S0001/S0002 best-effort language and breaks cron/dashboard usage);
**fetch CHANGELOG.md from the repo at a tag instead of release bodies** (kept as
fallback if a release body is empty — one extra best-effort GET, same failure rules);
**PyPI JSON API** (rejected for v0.1.0: PyPI publishing gates on trusted-publishing
config per S0001; GitHub Releases is the canonical mechanism now — the module isolates
this so the source can swap later).

## R4 — Scratch-venv management for `upgrade` verify: uv

**Decision**: Verify environments are managed with **uv** (`uv venv` + `uv pip
install`), stored under `~/.sane/venvs/sane-core-<version>/` — one venv per substrate
version, reused across verify runs and across apps (ADR_S0002 Consequences:
"caching scratch venvs keyed on substrate version"). Preparation of a venv:

1. `uv venv ~/.sane/venvs/sane-core-<version>` (Python 3.11+ interpreter).
2. Install the candidate substrate:
   `uv pip install "sane-core @ git+https://github.com/Tortu-Sane/sane-core@v<version>"`
   — the pre-PyPI install path S0001 documents. Substrate test extras installed via
   the package's test extra when declared.
3. Write a `.sane-scratch.json` stamp (substrate version, created-at, sane-base
   version, "complete" marker). A missing/incomplete stamp marks the venv corrupt →
   deleted and rebuilt (spec edge case). `--rebuild` forces this manually.

The verify run itself copies the app's test suite (and the substrate's test suite from
the installed candidate) into a per-run temp workspace, executes each suite with the
scratch venv's interpreter (`~/.sane/venvs/.../bin/python -m pytest --json-report` or
equivalent parseable output), and collects results for the report. The app's own venv
and lockfiles are never touched; the app's non-substrate dependencies are installed
into the scratch venv per-run from the app's backend project file (kept out of the
cached venv so the cache stays keyed purely on substrate version — the app-dep overlay
uses `uv pip install --prefix` into the temp workspace, or a per-run `--system`-free
overlay; exact mechanism is an implementation detail behind the `scratch` module's
interface).

**Rationale**: uv is already the portfolio's Python package manager (sane-core
constitution Principle V; ADR_S0001 Neutral: "sane-base will need to manage temporary
uv environments"). It is fast enough to make cache-miss verify tolerable and its
`uv venv`/`uv pip` surface is stable. Version-keyed caching matches S0002's stated
mitigation for the scratch-venv cost.

**Alternatives considered**: **python -m venv + pip** (rejected: an order of magnitude
slower on cache miss; uv is already a stack-wide prerequisite); **uvx / uv tool run**
(rejected: designed for tools, not for composing substrate + app test deps);
**docker-isolated verify** (rejected for v0.1.0: heavier prerequisite, slower loop;
revisit if native-dependency skew ever bites — noted for v0.2.0 consideration);
**per-app scratch venvs** (rejected: defeats cross-app cache reuse, S0002 names the
cache key as substrate version).

## R5 — Atomic-abort mechanism for `init`: staged render + guarded finalize

**Decision**: A two-stage transaction, honoring "abort leaves an empty target
directory" (ADR_S0002 §3) while acknowledging that venvs and `node_modules` are not
relocatable after creation:

- **Stage A — pure render, fully staged.** After prompt validation and preflight
  (required tools on PATH, target directory absent-or-empty check, writable parent),
  the entire file tree is rendered into a hidden staging directory **under the same
  parent** as the target (`.<app>.sane-staging-<nonce>/`, same filesystem ⇒ `rename`
  is atomic). Nothing outside staging is written. On any render failure: delete
  staging; the target (if init created it) is removed; exit non-zero. On success the
  staged tree is moved into the target with `os.rename` (or per-entry rename into a
  pre-created empty target). Renders are pure — no network, no subprocesses — so
  Stage A failures are rare and cheap.
- **Stage B — effectful phases, guarded rollback.** Git init + starter commit,
  backend dependency install (`uv sync`), frontend dependency install
  (`pnpm install`), dev-server config materialization (best-effort mkcert), and the
  hello-world smoke check all run **in the final location**, because venv paths,
  lockfile metadata, and the smoke boot must see real paths (a venv created in
  staging breaks on rename — `pyvenv.cfg` and script shebangs embed absolute paths).
  Stage B runs inside a transaction guard that on any failure (including
  KeyboardInterrupt/SIGTERM, via signal-aware context manager) **deletes everything
  inside the target directory**, leaving it empty, then exits non-zero with the
  failed phase named. This is safe because the precondition guarantees init owns
  every byte in that directory (it was absent or empty at start).
- **Residue detection.** If cleanup itself was killed (rare double-failure S0002
  accepts), the next `init` run detects a non-empty target — including a leftover
  staging sibling — and instructs `rm -rf` before retry (spec edge case; matches
  S0002's stated mitigation).
- **Hello-world smoke check** (final Stage B phase): boot the scaffolded backend on
  an ephemeral port and poll its health endpoint for HTTP 200; boot the frontend dev
  server on an ephemeral port and poll `/` for HTTP 200 containing the app-prefix
  marker; both bounded by timeouts; processes are torn down (process-group kill) in
  all outcomes.

**Rationale**: A pure stage-and-rename covers the failure class where atomicity is
cheap (rendering), and the guarded-delete covers the class where atomicity is
physically unavailable (installs), while the directory-ownership precondition makes
guarded-delete provably safe. The alternative — running installs in staging and
renaming after — silently ships broken venvs.

**Alternatives considered**: **everything staged, rename last** (rejected: venv
non-relocatability; `pnpm` symlinked store paths also break); **journal/undo-log of
created paths** (rejected: strictly more complex than delete-all under an ownership
precondition, and its failure mode is worse — a stale journal deletes user files);
**scaffold without installs, tell the operator to run install themselves** (rejected:
violates S0002's "reaches hello-world boot" contract).

## R6 — Foundational-migration snapshot source at init time

**Decision**: The A-half snapshot (ADR_S0001 §3: init snapshots foundational
migrations) ships **inside the template set** — the scaffold's
`backend/alembic/versions/` templates are the pinned sane-core release's foundational
migration files, imported into the template tree as part of each sane-base release's
"bump the pin" task. init therefore performs the snapshot by rendering, with no
network fetch and no sane-core import (Principle VI holds).

**Rationale**: The template set already targets exactly one sane-core version per
sane-base release (R2); carrying the matching migration snapshot in the same tree
keeps init offline and makes the snapshot content reviewable in sane-base's own PRs.
The refresh cost is bounded: foundational schemas (auth/theme/registry) are
rarely-changing by definition.

**Alternatives considered**: **extract migrations from a downloaded sane-core sdist at
init** (rejected: network at scaffold time, and unzipping a release artifact to read
files skirts Principle VI's spirit); **install sane-core into a temp venv and read its
migrations directory** (rejected: slowest option; imports substrate machinery).

## R7 — SemVer + TOML handling (supporting decisions)

**Decision**: SemVer parsing/comparison via a small internal `semver.py` (strict
SemVer 2.0.0 regex + tuple compare — the manifest pins and release tags are SemVer per
S0001, and `packaging.version` implements PEP 440, which accepts/normalizes strings
SemVer rejects). Manifest I/O via **tomlkit** (round-trip, comment- and
format-preserving — init writes `[tool.sane]` into a pyproject.toml that humans and
other tools will edit; `tomllib` is read-only and stdlib `toml` writing would destroy
formatting). Doctor's schema validation is hand-rolled over the parsed table (five
required fields, types, SemVer parse) — no pydantic dependency for one small schema.

**Alternatives considered**: `packaging.version` (rejected: PEP 440 ≠ SemVer;
`1.0.0-alpha.1` fails to parse), `semver` PyPI package (fine, but ~40 lines of regex
avoids a dependency for two operations), pydantic for the manifest model (rejected:
one flat five-field schema doesn't justify the dependency in a pipx-installed CLI).

---

All Technical Context unknowns resolved — no NEEDS CLARIFICATION remain.
