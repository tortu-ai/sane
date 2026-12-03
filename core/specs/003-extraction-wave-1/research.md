# Research: Extraction Wave 1 — Blog Target Fulfillers to sane-plugins

**Feature**: 003-extraction-wave-1 | **Date**: 2026-07-04

Phase 0 output. R1–R9 resolve every packaging/tooling mechanism question for the
first out-of-tree plugin packages. These decisions are the **sane-plugins packaging
doctrine** waves 2–3 (and the remaining 13 stubs) copy. Bias throughout: boring,
uv-native, zero new dependencies.

---

## R1 — Per-plugin pyproject naming & entry-point contract

**Decision**: Each plugin directory `sane-plugins/<category>/<id>/` is one pip
distribution named **`sane-plugin-<id>`** (ADR_S0005 §3, binding), import package
**`sane_plugin_<id>`** (flat layout, mirroring sane-core's `packages = ["app"]`
hatchling convention), declaring exactly one entry point whose **name equals the
plugin id equals `<id>`**:

```toml
# sane-plugins/core/publish/pyproject.toml
[project]
name = "sane-plugin-publish"
version = "0.1.0"
requires-python = ">=3.11,<3.13"
license = "Apache-2.0"
dependencies = ["sane-core>=0.5.0,<0.6"]

[project.entry-points."sane.plugins"]
publish = "sane_plugin_publish.plugin:PublishPlugin"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["sane_plugin_publish"]
```

Consuming apps pin per ADR_S0013 §1: `[tool.sane.plugins] "sane-plugin-publish" =
"0.1.0"` (or `git+https://github.com/Tortu-Sane/sane-plugins@publish-v0.1.0#subdirectory=core/publish`
pre-PyPI, matching S0001's GitHub-install posture — the pin gate accepts `git+…@ref`
strings by name).

**Rationale**: `sane-plugin-<id>` is locked by ADR_S0005; entry-point-name = plugin
id keeps the loader's status rows, `SANE_PLUGINS_DISABLED` values, and the
directory name all congruent — one identifier per plugin, everywhere. Hatchling +
flat package mirrors sane-core exactly (no new build backend to learn).

**Alternatives**: `src/` layout (rejected — sane-core doesn't use it; consistency
beats orthodoxy at this scale); namespace package `sane_plugins.publish`
(rejected — namespace packages complicate entry-point resolution and editable
installs for zero benefit).

**⚠ HPO flag**: plugin ids change `blog-targets` → `publish` + `aggregate`
(operator-visible in `GET /api/v1/plugins` and `SANE_PLUGINS_DISABLED`). Alternative
is keeping id `blog-targets` inside the publish package, which breaks the
id/entry-point/directory congruence. Recommendation: rename, note in 0.5.0
BREAKING. **Needs Doug's ruling before T-implementation starts.**

## R2 — Where the adapter code lives (one package or two)

**Decision**: The Ghost/Substack/Medium adapter classes (and the `PlatformAdapter`
ABC + shared shapes from `workspace/adapters/base.py`) live **once**, in
`sane_plugin_publish.adapters`. `sane-plugin-aggregate` declares a pip dependency
on `sane-plugin-publish` (same-minor range `>=0.1.0,<0.2`) and binds the same
classes to `core/aggregate`. Directory ↔ package map:

- `core/publish/` → `sane-plugin-publish`: adapters + 3 `TargetDescriptor`s + 3
  `core/publish` bindings (`PublishPlugin`).
- `core/aggregate/` → `sane-plugin-aggregate`: 3 `core/aggregate` bindings
  (`AggregatePlugin`), importing adapters from the publish package.

**Rationale**: One adapter class implements both socket Protocols (`publish()` +
`get_stats()` — that is ADR_S0004's target-adapter pattern working as designed);
duplicating it across packages guarantees drift. The publish package is the natural
owner (publishing is the primary capability; stats is derived). An inter-plugin pip
dependency is ordinary and explicitly fine under S0013 ("ordinary Python
distributions").

**Alternatives**: single package fulfilling both sockets (rejected — Doug's Wave-1
direction populates both `core/publish` and `core/aggregate`, and D7 locked them as
separate plugins); a third shared `sane-plugin-blog-adapters` lib (rejected —
three files don't justify a third distribution); splitting each adapter into a
publish-half and stats-half class (rejected — fights the ADR_S0004 pattern).

**⚠ HPO flag**: this makes `core/aggregate` a thin binding package whose substance
lives in `core/publish`. If Doug prefers substance-parity, the fallback is the
single-package alternative — cheaper, but leaves `core/aggregate/` an empty dir.

## R3 — Plugins' dependency on sane-core

**Decision**: `sane-core>=0.5.0,<0.6` as a plain requirement. Plugins import only
the public plugin surface: `app.plugins.base` (BasePlugin, TargetDescriptor,
Modality, Maturity), `app.plugins.sockets.base` (SocketBinding),
`app.plugins.sockets.{publish,aggregate}` (specs + payload shapes),
`app.plugins.sockets.testing` (assert_fulfills, tests only), and
`app.connections.models.ConnectionType` (stays substrate through W1–W3 per
Inventory v2). The `<0.6` cap is deliberate: pre-1.0, sane-core minors may break
(S0001); each sane-core minor bump is a deliberate plugin re-release.

**Noted, not solved here**: sane-core installs a top-level `app` package — a
generic name that will collide if any consuming venv contains another `app`.
Acceptable today (single-substrate venvs); renaming the import package is a future
MAJOR-shaped decision, out of scope.

## R4 — Monorepo workspace tooling: uv workspace

**Decision**: A **uv workspace** rooted at `sane-plugins/` with **explicit
members** (globs would trip over the 13 pyproject-less stub dirs):

```toml
# sane-plugins/pyproject.toml (virtual root — not a distribution)
[project]
name = "sane-plugins-workspace"
version = "0"
requires-python = ">=3.11,<3.13"

[tool.uv]
package = false

[tool.uv.workspace]
members = ["core/publish", "core/aggregate"]   # grows one line per wave

[tool.uv.sources]
sane-core = { path = "../sane-core/backend", editable = true }
sane-plugin-publish = { workspace = true }

[dependency-groups]
dev = ["pytest>=8.3.0", "pytest-asyncio>=0.24.0", "pytest-cov>=6.0.0", "ruff>=0.8.0"]
```

One `uv.lock` at the workspace root; `sane-core` resolves from the sibling checkout
(the standard AOF layout puts both repos under `work/projects/sane/`). CI or a
non-sibling checkout overrides the source with a `git+…@v0.5.0` URL — same
mechanism, one line.

**Rationale**: uv workspaces are the boring native answer for a Python monorepo of
independent distributions: one lock, per-package builds (`uv build --package`),
per-package test runs (`uv run --package <dist> pytest`). No Pants/Bazel/poetry
plugins, no new tooling.

**Alternatives**: independent per-plugin venvs with no workspace (rejected —
N locks, N sane-core resolutions, drift); glob members `core/*` (rejected until all
stubs carry pyprojects).

## R5 — Shared pytest harness

**Decision**: **The substrate's own testing surface is the harness.** Plugins get
no bespoke framework:

1. Conformance: `app.plugins.sockets.testing.assert_fulfills` (shipped by
   sane-core since 0.4.0) proves each adapter against each `SocketSpec`.
2. Behavior: adapter HTTP tests ported from sane-core's
   `test_workspace_adapters.py`, using `httpx.MockTransport` — plain
   pytest + pytest-asyncio, config copied from sane-core's
   `[tool.pytest.ini_options]` (asyncio_mode = auto, strict markers,
   filterwarnings error).
3. Manifest/binding shape: instantiate the plugin class directly and assert
   `fulfills`/`targets` rows — no running app needed.
4. Loader integration (does the entry point resolve?) is tested ONCE, in
   sane-core's suite via the real installed packages (R6) — plugin suites do not
   re-test the host.

Each plugin carries `tests/` beside its package; dev deps come from the workspace
root dependency-group. Invocation: `uv run --package sane-plugin-publish pytest
core/publish/tests` (wrapped in `sane-plugins/scripts/test.sh` looping members).

**Rationale**: sane-core already ships the conformance tooling precisely so plugin
repos don't invent one (ADR_S0003 §3). Anything more (a shared fixtures package)
is speculative until a second wave demonstrates repeated fixtures.

## R6 — sane-core suite coverage of extracted plugins during transition

**Decision**: sane-core consumes the plugin packages as **dev-group path
dependencies + real pins**:

```toml
# sane-core/backend/pyproject.toml (additions)
[dependency-groups]
plugins = [
  "sane-plugin-publish==0.1.0",
  "sane-plugin-aggregate==0.1.0",
]

[tool.uv.sources]
sane-plugin-publish = { path = "../../sane-plugins/core/publish", editable = true }
sane-plugin-aggregate = { path = "../../sane-plugins/core/aggregate", editable = true }

[tool.sane]

[tool.sane.plugins]
"sane-plugin-publish" = "0.1.0"
"sane-plugin-aggregate" = "0.1.0"
```

`uv sync` (default groups) installs them; the loader's walk-up finds
`backend/pyproject.toml`'s pin table; the suite's publisher/aggregator/router tests
run against the real packaged fulfillers with **behavioral assertions unchanged** —
imports of `app.workspace.adapters.ghost` in `test_workspace_publisher.py` become
`sane_plugin_publish.adapters.ghost`. Adapter *unit* tests move out with the code
(FR-005); sane-core keeps the *integration* seam (dispatch through installed
plugins). A dedicated test asserts the no-plugins degradation path (US2) by booting
the app factory with an empty pin table (`SANE_PYPROJECT_PATH` pointed at a
`tmp_path` pyproject — the seam spec 002 built).

**Rationale**: "test extras" vs "path dev-dependency" resolves to *both*: the
dependency-group is the extras mechanism uv natively understands, and the
`[tool.uv.sources]` path entries make it editable against the sibling checkout.
Exact-version pins keep the host's pin gate honest in dev (editable installs still
report their real version).

**Consequences to document**: (a) `uv sync --no-default-groups` (or any install
without the `plugins` group) + the pin table ⇒ `plugin.missing` **hard boot
failure** — the 0.5.0 dev-setup note must say "sync with default groups"; (b)
sane-core CI must check out sane-plugins as a sibling (or override the uv sources
to `git+…@<tag>`) — **CI wiring flagged to Doug/OPS**, not solved in this spec.

## R7 — Release mechanics & shape

**Decision**:

- **sane-core 0.5.0** — MINOR with a `BREAKING` CHANGELOG section (permitted
  pre-1.0 per S0001): blog built-ins leave the tree; upgrade note = "pin + install
  `sane-plugin-publish` / `sane-plugin-aggregate` to keep blog publishing; plugin
  ids `blog-targets` → `publish`/`aggregate`". No schema change; no API surface
  change beyond plugin-listing rows.
- **sane-plugins first releases** — `sane-plugin-publish 0.1.0`,
  `sane-plugin-aggregate 0.1.0`; per-plugin CHANGELOGs; monorepo itself
  unversioned (sane-plugins Constitution). Git tags namespaced per plugin:
  **`publish-v0.1.0`**, **`aggregate-v0.1.0`** (the `<id>-vX.Y.Z` convention the
  pre-PyPI `git+…@tag` pins reference).
- Order of operations: tag sane-plugins first, then release sane-core 0.5.0 whose
  dev environment consumes them — but land both in one coordinated session since
  sane-core's suite gates on the packages existing.

**⚠ HPO flag**: per-plugin tag convention (`publish-v0.1.0`) is proposed here, not
previously ruled. Cheap to change until the first tag is pushed.

## R8 — What explicitly does NOT move (parity guards)

Per Inventory v2 and FR-008: sockets + payload shapes
(`app/plugins/sockets/{publish,aggregate}.py`), the engines
(`workspace/{publisher,aggregator}.py`), `workspace/models.py`
(`PublicationAttempt` — table stays in sane-core's Alembic chain, ADR_S0001
A-half), `workspace/router.py` + `schemas.py` (W3 scope), the Sane App Contract
routes, `ConnectionType`. The `PlatformAdapter` ABC + `SaneContent`/shape
dataclasses in `adapters/base.py` move WITH the adapters (plugin-side plumbing;
conformance is judged against the socket Protocols only, ADR_S0003 §3 — resolves
v1 inventory open question 7). Because `PublishPayload` mirrors `SaneContent`
field-for-field and Protocol conformance is structural, moved adapters keep working
against engine-constructed payloads with no signature change.

## R9 — No data-model.md

No entity, table, enum, or migration changes anywhere in this wave (R8). Per the
house template, `data-model.md` is produced only when the design touches data
shape; plan.md records this justification. The next schema-relevant call is spec
004's per-table A-half-vs-strategy-C ruling for `themes`.
