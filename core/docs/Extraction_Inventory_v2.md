# Sane Core Extraction Inventory — v2

**Created:** 2026-07-04
**Baseline:** `main` @ v0.4.0 (`596a01f`)
**Supersedes:** v1 — `docs/Sane_Core_Extraction_Inventory.md` on the unmerged branch
`docs/extraction_inventory` (commit `f8dbe49`, 2026-06-18). **v1 is SUPERSEDED by this
document.** The branch stays as a historical record and must not be merged; every
classification below is re-derived against the current tree.
**Authors:** Doug Daulton (HPO), Claude
**Purpose:** Track C revalidation. Drives the extraction wave specs:
Wave 1 = `specs/003-extraction-wave-1/` (blog target fulfillers → sane-plugins),
Wave 2 = spec 004 (app-registry + theming), Wave 3 = spec 005 (design-agent /
content / workspace split).
**Status:** Documentation only. No code moves in this document.

---

## What changed since v1 (why a v2 exists)

v1 classified a pre-0.2.0 tree with six labels (KEEP / EXTRACT-PRODUCT /
EXTRACT-PLUGIN / SPLIT / RENAME-IN-PLACE / DEFER). Four things have landed since
that make roughly a third of v1's calls stale:

1. **v0.3.0 rename executed as a hard cut.** Every `RENAME-IN-PLACE` row in v1 is
   **done and closed**: `is_helm_admin` → `is_sane_admin`, `HelmConfig` →
   `SaneConfig`, `helm_session` → `sane_session`, `keys/helm_sso.pem` →
   `keys/sane_sso.pem`, the Helm App Contract → **Sane App Contract**
   (`/.well-known/sane-manifest.json`, `/api/v1/sane/*`, `type: "sane-app"`,
   `auth.type: "sane-sso"`), `HELM_MODEL_*` removed. This **supersedes triage
   D1/D2/D3**, which v1 treated as binding (v1's "keep `helm-*` URLs per D1" is
   obsolete). The RENAME-IN-PLACE label therefore does not exist in v2.
2. **The plugin host shipped (spec 002, ADR_S0013/S0003/S0004, v0.4.0).** Plugins
   are discovered via `sane.plugins` entry points, gated by `[tool.sane.plugins]`
   pins; sockets `core/publish` + `core/aggregate` (both FANOUT) live at
   `backend/sane_core/plugins/sockets/`. v1's "1.2 socket-loader spec" precondition is met.
3. **Publisher/aggregator are already socket consumers.** `workspace/publisher.py`
   and `aggregator.py` dispatch through `host.dispatch_fanout(PUBLISH|AGGREGATE, …)`;
   the `_ADAPTER_REGISTRY` dict is gone. This **inverts v1's biggest call**: v1 sent
   the fan-out/fan-in *engines* to `sane-plugins/core/publish|aggregate` (per the
   pre-host reading of D7). Post-002, the engines are substrate **socket consumers
   and stay in sane-core**; what extracts to `core/publish` / `core/aggregate` is the
   **fulfiller side** — the target adapters and their socket bindings. The
   sane-plugins stub READMEs for `core/publish` / `core/aggregate` (which still
   describe the engines moving) are superseded on that point by this inventory and
   spec 003.
4. **`blog-targets` exists** (`plugins/builtin/blog_targets.py`, new since v1) —
   the Ghost/Substack/Medium adapters are already packaged behind a `BasePlugin`
   with six socket bindings, riding the same entry-point path external plugins use.
   Wave 1 is therefore a *re-homing* of an already-plugin-shaped unit, not a
   refactor.

Other deltas called out inline: the Helm-branded frontend sub-pages v1 listed
(`workspace/analytics`, `content/{compose,published,analytics}`,
`quarry/{jobs,library,sources}`) no longer exist — each module is a single page now;
`frontend/lib/api/plugins.ts` is new (KEEP); the `builtin/__init__.py` "DELETE"
call from v1 is obsolete (it is now a side-effect-free package that stays while any
built-in remains).

## Labels

- **KEEP-SUBSTRATE** — stays in sane-core.
- **EXTRACT** — leaves sane-core; destination + wave given.
  Destinations: `sane-plugins/core/<id>` or `companion/<id>` (pip package
  `sane-plugin-<id>` per ADR_S0005 §3 / ADR_S0013 §1), or **distribution**
  (the first Sane distribution, helm via `sane init` — handoff package, not a
  pip plugin).
- **SPLIT** — part stays, part leaves; plugin-side vs distribution-side named.

Waves: **W1** = spec 003 (this cycle). **W2** = spec 004 (app-registry + theming).
**W3** = spec 005 (design-agent / content / workspace split). **W4+** = no spec yet
(connections capability split per D12, lumen per D13, distribution frontend handoff).

---

## Backend — `backend/sane_core/` (83 files)

### Substrate core (KEEP-SUBSTRATE)

| Path | Notes / delta from v1 |
|---|---|
| `app/__init__.py`, `main.py`, `database.py`, `deps.py` | Same as v1. `main.py` runs the plugin loader pre-router + shutdown hooks (new since v1). |
| `app/api/{__init__,v1/__init__}.py`, `api/v1/health.py` | Same as v1. |
| `app/api/v1/well_known.py` | v1: SPLIT + rename. Now **KEEP** — 0.3.0 hard cut done; serves `sane-manifest.json` / `sane-public-key` only. |
| `app/auth/**` (12 files) | KEEP, unchanged from v1. Renames done. |
| `app/cli/**` (3 files) | KEEP. Renames done. |
| `app/dev/**` (6 files) | KEEP per ADR_S0010. `SaneConfig` rename done. |
| `app/plugins/{__init__,base,loader,registry,router,schemas}.py` | KEEP — this IS the host (ADR_S0013). `loader.py` new since v1. |
| `app/plugins/sockets/**` (6 files) | KEEP — socket catalog + host + testing helpers (`assert_fulfills`). All new since v1. Socket Protocol signatures are MAJOR-bump surface (ADR_S0001 §1). |
| `app/plugins/builtin/__init__.py` | v1: "EXTRACT — delete". Now **KEEP**: side-effect-free package docstring home for remaining built-ins; empties naturally at W3 when design-agent leaves. |
| `app/connections/{__init__,crypto,tokens,service,router,providers/__init__}.py` (6) | KEEP — Fernet primitives, delegated tokens, base CRUD, empty provider socket. Same as v1's substrate half of the D9/D12 split. |
| `app/workspace/__init__.py` | KEEP. |
| `app/workspace/publisher.py` | **KEEP — DELTA.** v1: EXTRACT engine → `core/publish`. Post-002 it is the substrate *consumer* of the `core/publish` socket (Tier-3 via `host.dispatch_fanout`, Tier-1/2 via Sane App Contract POST). Stays. |
| `app/workspace/aggregator.py` | **KEEP — DELTA.** Same inversion; substrate consumer of `core/aggregate`. |
| `app/workspace/models.py` (`PublicationAttempt`) | **KEEP — DELTA.** v1 moved it with the engine. The engine stays, so the table stays; `publication_attempts` remains in sane-core's Alembic chain (ADR_S0001 A-half: foundational tables live in the substrate chain even when consuming code is plugin-shaped). |

**Backend KEEP-SUBSTRATE: 52 files.**

### EXTRACT

| Path | Destination | Wave | Delta from v1 |
|---|---|---|---|
| `app/plugins/builtin/blog_targets.py` | split across `sane-plugins/core/publish` (publish bindings + adapters) and `sane-plugins/core/aggregate` (aggregate bindings) — pip dists `sane-plugin-publish`, `sane-plugin-aggregate` | **W1** | New file since v1. v1 sent the adapters to `companion/blog-publish/` per D10 — **superseded**: per HPO direction the canonical default fulfillers live in `core/publish` + `core/aggregate` (they are the sockets' default fulfillers per ADR_S0005 "core iff canonical default fulfiller"). `companion/blog-publish` remains available for *future third-party-authored* blog targets. |
| `app/workspace/adapters/{__init__,base,ghost,medium,substack}.py` (5) | `sane-plugins/core/publish` (`sane_plugin_publish.adapters`) | **W1** | v1: `companion/blog-publish` — superseded as above. `base.py`'s `PlatformAdapter` ABC + `SaneContent` move with the adapters (conformance is judged against the socket Protocols, ADR_S0003 §3; the ABC is plugin-side plumbing, resolving v1 open question 7). |
| `app/registry/**` (6) | `sane-plugins/core/app-registry` (`sane-plugin-app-registry`) | W2 | Same destination as v1 (D7). Poller lifespan startup moves from `main.py` into the plugin via its lifecycle hooks — mechanism now exists (ADR_S0013 §5). `registered_apps` table: **stays in sane-core's Alembic chain** per ADR_S0001 A-half (foundational, has inbound FK from `publication_attempts`) — DELTA from v1, which moved the migration into the plugin. Spec 004 must confirm. |
| `app/themes/**` (6) | `sane-plugins/core/theming` (`sane-plugin-theming`) | W2 | Same as v1 (D11). `themes` table location: same A-half question as registry — spec 004 decides; default is stay-in-substrate-chain. |
| `app/plugins/builtin/design_agent.py`, `design_agent_router.py` (2) | `sane-plugins/core/theming` (adapter of the theming plugin per D11/D18) | W3 | Same destination as v1; wave moved to 3 per HPO wave plan (theming CRUD extracts W2; the LLM adapter follows W3 together with the content/workspace split so `config.py`'s LLM fields can move once, toward `core/lumen` per D13). |

**Backend EXTRACT: 20 files** (W1: 6, W2: 12, W3: 2).

### SPLIT

| Path | Plugin-side | Distribution-side / substrate remainder | Wave |
|---|---|---|---|
| `app/config.py` | LLM fields (`anthropic_api_key`, `openai_api_key`, `ollama_base_url`, `sane_model_provider/_name`) → `core/lumen` per D13 (or ride with design-agent at W3) | Substrate baseline settings stay (`Settings`), incl. `plugins_disabled` / `sane_pyproject_path` (new since v1) | W3/W4 |
| `app/api/v1/router.py` | `registry` + `themes` mounts leave at W2 (plugin host mounts plugin routers) | Substrate keeps health/auth/connections/plugins/dev mounts + `SANE_CONTRACT_PREFIX` content mounts (decided at W3); `workspace` mount decided at W3 | W2+W3 |
| `app/connections/models.py`, `schemas.py` | `ConnectionType` members + credential-union variants extract to capability plugins per D12 (`PLATFORM_*` → `core/publish`; `LLM_*` → `core/lumen`; oauth/api-key members → `core/{oauth,api-key}-connect`) — **deferred; the enum stays intact through W1–W3** (adapters keep importing it from substrate) | Base `Connection` model, enum shell, union discriminator stay | W4+ |
| `app/content/**` (5) | — | **DELTA from v1** (v1: EXTRACT-PRODUCT to helm). Post-0.3.0 these are the **Sane App Contract reference implementation** (`/api/v1/sane/content/*`), and the substrate keeps the contract routes. Spec 005 + the still-open D8 decide how much of Post/Tag/Media serving is substrate contract vs product content UX. Until then: SPLIT, no code moves. | W3 |
| `app/workspace/router.py`, `schemas.py` | Wire shapes already live in the sockets | Product workflow endpoints (`/workspace/publish`, `/workspace/analytics` orchestration) → distribution at W3; a thin substrate surface may remain | W3 |

**Backend SPLIT: 11 files.**

### Backend tests + migrations

- Tests follow their module. **W1 moves exactly one test file**:
  `tests/test_workspace_adapters.py` → per-plugin suites in sane-plugins.
  `test_workspace_publisher.py` / `test_workspace_aggregator.py` **stay** (they test
  the substrate consumers) but must source fulfillers from the installed plugin
  packages after W1. W2 moves `test_registry_*` + `test_themes_router`; W3 moves
  `test_design_agent`.
- **Migrations: none move in W1** (no schema is touched — `publication_attempts`,
  `connections`, `registered_apps` all stay). Per ADR_S0001's A-half, foundational
  tables remain in sane-core's Alembic chain even after their consuming code
  extracts; the plugin-authored-migration path (S0001 strategy C via `sane-cli
  sync-migrations`) applies only to *new* plugin-owned tables. This retires v1's
  cross-repo FK-ordering risk (`publication_attempts` ↔ `registered_apps`) — both
  tables stay in one chain. Spec 004/005 must re-confirm for `themes` and any
  content tables.

---

## Frontend — `frontend/` (60 modules; config scaffolding + `public/` excluded as KEEP)

### KEEP-SUBSTRATE (28)

| Path | Notes / delta |
|---|---|
| `app/layout.tsx`, `app/page.tsx` | KEEP. Post-login/root landing target for a plugin-less substrate remains v1 open question 6 — resolve at W3 when `/dashboard` leaves (recommend `/account`). |
| `app/login/page.tsx`, `app/auth/check-email/`, `app/auth/verify/` | KEEP — substrate auth UI. |
| `app/(app)/account/page.tsx` | KEEP. |
| `components/Theme_Toggle.tsx`, `components/shell/Detail_Drawer.tsx`, `Sidebar_User.tsx` | KEEP (v1 same). |
| `components/ui/*` (11) | KEEP; D17 `@sane/ui` npm publication still future work. |
| `lib/api/{client,auth,dev}.ts` | KEEP. Renames done. |
| `lib/api/plugins.ts` | **KEEP — new since v1** (spec 002 T016): typed `GET /api/v1/plugins` client + `listLoadedPlugins()`. |
| `lib/stores/auth.ts`, `lib/theme-injector.ts`, `lib/utils.ts`, `proxy.ts` | KEEP. `sane_session` rename done. |

### EXTRACT (21)

| Path | Destination | Wave |
|---|---|---|
| `app/(app)/themes/page.tsx`, `lib/api/themes.ts` | `sane-plugins/core/theming` (frontend delivery mechanism TBD in spec 004 — plugin-shipped page vs distribution template copy per D17) | W2 |
| `app/(app)/registry/page.tsx`, `lib/api/registry.ts` | `sane-plugins/core/app-registry` | W2 |
| `app/(app)/design-agent/page.tsx`, `lib/api/design_agent.ts` | `sane-plugins/core/theming` | W3 |
| `app/(app)/{dashboard,workspace,content,quarry,ledger}/page.tsx` (5) | distribution handoff. DELTA: v1's sub-pages (`workspace/analytics`, `content/compose\|published\|analytics`, `quarry/jobs\|library\|sources`) no longer exist — one page each. | W3 |
| `components/shell/{Toolbar,Subbar,Context_Bar,App_Footer}.tsx` (4) | distribution (Helm-branded chrome) | W3 |
| `lib/api/content.ts` | distribution | W3 |
| `lib/modules/{Registry,Colors,Types}.ts` (3), `lib/hooks/Use_Active_Module.ts`, `lib/stores/Shell.ts` | distribution (Helm module/domain UX abstraction) | W3 |

### SPLIT (11)

| Path | Plugin-side | Distribution-side / substrate remainder | Wave |
|---|---|---|---|
| `app/(app)/layout.tsx` | — | Auth-guard + hydration stay substrate; ShellGrid wrapping goes with the distribution shell | W3 |
| `app/(app)/settings/page.tsx` | Plugin-provided settings panels (long-term) | Substrate shell + Connections/Appearance/Security/System/Dev-Tools panels stay; Modules/Domains panels → distribution (v1 open question 2 — recommendation (a), slot pattern, still stands) | W3 |
| `app/(app)/connections/page.tsx` | Per-provider form fields follow their capability plugins (W4+, with D12) | Hub shell (table + CRUD scaffold) stays | W4+ |
| `components/shell/{Shell_Grid,Sidebar,Module_Accordion,Domain_Ribbon,Domain_Selector}.tsx` (5) | — | Generic layout primitives stay / get genericized; Helm 6-row shape + module accordion semantics → distribution | W3 |
| `lib/api/connections.ts` | Per-provider `CredentialPayload` variants → capability plugins | Base CRUD wrappers stay | W4+ |
| `lib/api/workspace.ts` | — | Splits with `workspace/router.py` at W3 | W3 |
| `app/globals.css` | — | Substrate token variables stay; `--mod-*` Helm module colors → distribution | W3 |

---

## Summary

| Bucket | Backend | Frontend | Total |
|---|---|---|---|
| KEEP-SUBSTRATE | 52 | 28 | **80** |
| EXTRACT | 20 | 21 | **41** |
| SPLIT | 11 | 11 | **22** |
| **Total classified** | **83** | **60** | **143** |

**Wave 1 (spec 003) touches exactly:** `plugins/builtin/blog_targets.py` +
`workspace/adapters/*` (6 backend files) + `tests/test_workspace_adapters.py`, with
consumer-test/pyproject/doc edits. No schema. No frontend besides the `fe-build`
regression gate.

### Key deltas from v1 (recap)

1. **Engines stay; fulfillers extract.** v1's `core/publish`/`core/aggregate` =
   engines; v2 = target adapters + bindings. The stub READMEs in sane-plugins are
   superseded on this point.
2. **Adapters' destination changed**: `companion/blog-publish` (v1, D10) →
   `core/publish` (+ bindings in `core/aggregate`) per HPO wave-1 direction.
3. **All v1 RENAME-IN-PLACE rows closed** by v0.3.0's hard cut; D1/D2/D3 superseded.
4. **`content/` is no longer plain EXTRACT-PRODUCT** — it now backs the Sane App
   Contract routes the substrate keeps; reclassified SPLIT pending spec 005 + D8.
5. **No migrations move in W1–W2 by default** (ADR_S0001 A-half); v1's cross-repo FK
   ordering risk is retired.
6. **`builtin/__init__.py` survives** (side-effect-free) until W3.
7. **Frontend sub-pages v1 classified no longer exist**; `lib/api/plugins.ts` added.

### Open items carried forward (still Doug's)

- **D8** (Post/Tag/Media location) — still open; blocks final `content/` call (W3).
- **Settings page split pattern** (v1 Q2) — recommend slot pattern; decide by W3.
- **Substrate post-login landing** once `/dashboard` extracts (v1 Q6) — recommend
  `/account`; decide by W3.
- **`themes` / future plugin tables**: substrate-chain (A-half) vs plugin-authored
  (strategy C) — spec 004 must rule per table.
