<!-- SPDX-License-Identifier: Apache-2.0 -->

# Refactoring onto Sane — point an existing codebase at the base

> **Audience.** A developer with an existing app (pre-Sane, hand-rolled, or
> forked from an old sane-core checkout) who wants it running as a proper
> Sane distribution. For a brand-new app, read
> [`BUILDING_ON_SANE.md`](./BUILDING_ON_SANE.md) — this doc assumes you have
> history and domain code worth keeping.

## The doctrine

**The skeleton MUST come from `sane init`. Scaffold fresh; migrate
selectively INTO it. Never retrofit a pin onto an old tree.**

The temptation is always the reverse — keep the old repo, add a
`[tool.sane]` table, point some imports at `sane-core`, and call it a
distribution. Don't. A retrofitted tree has no provable relationship to the
canonical scaffold: `doctor` can't vouch for it, `upgrade` verify runs
against a layout the substrate never shipped, and every future sane-cli
improvement (dev-server config, migration snapshots, manifest fields) has to
be back-ported by hand. The scaffold is the contract; the only way to get the
contract is to be initialized from it.

What migrates is **your** material: domain code, specs, decision history,
data. What does not migrate is plumbing — the old repo's auth shims, config
loading, dev scripts, and vendored substrate code all get replaced by the
scaffold's pinned substrate.

## The step sequence

### 1. Init a fresh scaffold next to the old repo

```bash
cd ~/work
sane init myapp-next --prefix my --hostname my.example.com
```

(Prereqs, install, and prompt semantics: [`BUILDING_ON_SANE.md`](./BUILDING_ON_SANE.md).)
Keep the old repo untouched beside it. You now have two trees: the proven
scaffold and the source-of-material.

### 2. Boot hello-world (proof)

```bash
cd myapp-next
./scripts/dev.sh        # backend health 200; frontend renders the prefix
sane doctor        # five rows, no FAIL
```

Do not migrate anything until the empty scaffold boots and is doctor-clean.
This is your known-good baseline — every migration step below should return
to it.

### 3. Migrate spec-kit + charter history

Carry your `.specify/` artifacts (specs, plans, tasks, research) and any
charter/ADR history into the scaffold. Two rules:

- The scaffold's `.specify/memory/constitution.md` (Portfolio Constitution)
  is the baseline — merge your app-specific amendments into it rather than
  overwriting it with the old file.
- Decision history is append-only: bring old ADRs/specs across as-is and mark
  superseded ones, don't rewrite them.

### 4. Migrate domain code into the scaffold's backend + frontend

Move your business logic into the scaffold's `backend/app/domain/`, your
database and outside-service code into `backend/app/adapters/`, and your
endpoints into `backend/app/api/v1/`. Name the logic folder `domain`, never
`core`: "core" means sane-core. Then register your API surface through the
factory:

```python
app = create_sane_app(
    title="My App",
    description="...",
    extra_routers=[my_domain_router, my_other_router],
)
```

Your modules stay app-side; the substrate stays pinned. If the old code
copied or vendored substrate source (auth, sessions, themes, registry,
connections), delete the copies and consume the pinned `sane-core` modules
instead — a distribution never carries substrate source. Frontend pages and
components move into the scaffold's `frontend/` app tree the same way.

If the app was built ahead of Sane with ports and standalone adapters (sign-in,
sessions, tenancy stand-ins), the cutover is one pull request: scaffold, move
`domain/` in unchanged, replace the standalone adapters with sane-core's, delete
them, and add the sane-core pin. Tag the last pre-Sane commit `proto-final`
first, so the old version stays one checkout away without a second folder or
repo.

Migrate in slices, re-running the app's test suite and booting between
slices, so a failure points at one slice.

### 5. Port env/config to the naming conventions

Substrate configuration uses `SANE_*` names (`SANE_MODEL_PROVIDER`,
`SANE_MODEL_NAME`, `SANE_PLUGINS_DISABLED`, `SANE_PYPROJECT_PATH`) plus the
core settings (`SECRET_KEY`, `CONNECTIONS_MASTER_KEY`, `DATABASE_URL`, …) —
see the scaffold's `.env.example`. App-specific configuration uses your app
prefix (`<PREFIX>_*`). Distribution-prefixed aliases for substrate vars are
**not** supported — rename old vars rather than bridging them. Old
product-era names (e.g. `HELM_MODEL_*`) are dead as of sane-core 0.3.0.

### 6. Wire plugins via `[tool.sane.plugins]`

If the old app hard-wired integrations that now exist as plugins, replace
the wiring with pins in `backend/pyproject.toml`:

```toml
[tool.sane.plugins]
sp-example = "0.3.1"          # exact version, or "git+…@ref"
```

Installed ≠ active — the pin allow-list is what activates a plugin. The built-in
(Design Agent) loads without a pin; external plugins — including the blog
target fulfillers `sane-plugin-publish` / `sane-plugin-aggregate` since 0.5.0 —
need pin + install. Disable any plugin with `SANE_PLUGINS_DISABLED=<id,…>`.
Authoring your own: [`PLUGIN_DEV.md`](./PLUGIN_DEV.md).

### 7. Git history: fresh repo vs. subtree

Two workable options:

- **Fresh repo + reference link (recommended).** The scaffold's repo (one
  starter commit) becomes the canonical repo; the old repo is archived
  read-only and linked from the new README ("history lives in <old-repo>").
  Clean provenance, no scaffold/history entanglement. This matches the plan
  of record for the CareerForge and Helm migrations.
- **Subtree/graft the old history** into the new repo if you truly need
  `git log` continuity in one place. Costs: the imported history describes a
  tree layout that no longer exists, and bisects across the boundary are
  meaningless.

Either way, the old repo stops taking commits the day the scaffold boots
your domain code.

### 8. Test gate + doctor + first commit

Before declaring the migration done:

```bash
./scripts/test.sh        # or the scaffold's backend/frontend suites directly
sane doctor         # all five checks; exit 0
```

Then make the first real commit on the new repo and, if the app connects to
a Sane hub, confirm it serves the Sane App Contract surfaces
(`/.well-known/sane-manifest.json`, `/api/v1/health` — see
[`APP_CONTRACT.md`](./APP_CONTRACT.md)) before registering.

## The pre-1.0 caveat

sane-core is pre-1.0: **module boundaries still shift.** Workspace, Content,
and the built-in plugins are queued for extraction out of the substrate
(Track C), and pre-1.0 MINOR releases may carry BREAKING changes
(ADR_S0001). Don't design your app against internals that the changelog
marks as extraction-bound. Absorb each new sane-core release via
**flag → verify → fix → adopt** — `sane upgrade --check`, then
`sane upgrade`, then fix what the report names, then hand-edit the pin
and commit — with the per-release notes in
[`sane-dev/upgrades/`](https://github.com/Tortu-Sane/sane-dev/tree/main/upgrades)
as the map of what changed and why.

---

*Created 2026-07-04 against sane-cli v0.1.0 (scaffolds pinned to sane-core
0.4.0). Doctrine per ADR_S0001/S0002; scaffold-first migration matches the
CareerForge/Helm plan of record.*
