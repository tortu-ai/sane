# app-registry

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/app-registry/` is the **default app-registry-socket fulfiller** — the "phone book" of connected satellite apps in a Sane hub-and-spoke network. Locked in by triage decision D7 as a separate hub-install-only plugin (split from the original combined hub-services proposal alongside `plugins/publish/` and `plugins/aggregate/`).

When a Sane spoke app registers with a hub, this plugin records it: app metadata, the manifest fetched from `/.well-known/sane-manifest.json`, capabilities, base URL, last health-check timestamp. When the hub needs to fan out (`plugins/publish/`) or aggregate (`plugins/aggregate/`), it queries this registry for the satellite roster.

## What it does

- Fulfills sane-core's `app-registry-socket` — the abstract "track registered satellite apps" contract
- Provides the **RegisteredApp model + CRUD** (current `sane-core/backend/app/registry/`):
  - Registration (operator-initiated): record base URL, fetch manifest, validate, save
  - Listing / detail / unregister
  - Status tracking (active / unreachable / etc.)
- Provides the **manifest fetcher** (current `sane-core/backend/app/registry/service.py`):
  - `GET {base_url}/.well-known/sane-manifest.json` (substrate-renamed from `helm-manifest.json` per D2)
  - JSON validation against `ManifestSchema`
  - Network + parse error normalization (`ManifestFetchError`)
- Provides the **health poller** (current `sane-core/backend/app/registry/poller.py`):
  - Scheduled health checks against `{base_url}/health`
  - Status transitions logged for operator visibility
  - Configurable interval via `REGISTRY_HEALTH_INTERVAL_SECONDS`

## Architecture

**Socket**: `app-registry` (planned in sane-core/services/sockets/app-registry/) — not yet defined in sane-core
**Auto-install**: yes — but conditional on hub mode
**Hub-install-only**: **YES** — loaded only when `SANE_HUB_ENABLED=true`. Spokes never install this.

```
app-registry/
├── models.py             # RegisteredApp ORM
├── schemas.py            # ManifestSchema + public DTOs
├── service.py            # manifest fetch, CRUD
├── poller.py             # background health-check loop
├── sane-plugin.json
├── ui/                   # /registry management page
└── README.md
```

The substrate keeps the `.well-known/sane-manifest.json` self-description endpoint (every Sane app exposes it whether or not it's a spoke). This plugin owns the **consumer side** — fetching, validating, and tracking manifests from registered satellites.

## Source references

- `sane-core/backend/app/registry/models.py` — `RegisteredApp` + `AppStatus` ORM.
- `sane-core/backend/app/registry/service.py` — manifest fetch implementation (`fetch_manifest`, `MANIFEST_PATH`, `ManifestFetchError`). Note: currently fetches `/.well-known/helm-manifest.json` — rename to `sane-manifest.json` per D2.
- `sane-core/backend/app/registry/poller.py` — health-check poller.
- `sane-core/backend/app/registry/schemas.py` — `ManifestSchema` validation shape.
- `sane-core/backend/app/registry/router.py` — REST endpoints.
- `sane-core/frontend/app/(app)/registry/` — current Registry management UI.
- `sane-core/KICKOFF.md` Phase 2 — Registry design context (Phase 2 Checkpoint D).
- Triage decision **D7** — separate plugin.
- Triage decision **D2** — substrate exposes both `helm-*` AND `sane-*` well-known endpoints; this plugin reads `sane-manifest.json` going forward.

## Open questions for the Spec-Kit run

1. Does this plugin still need to read `helm-manifest.json` during the D2 transition window, or only `sane-manifest.json`?
2. Manifest schema versioning — how does the plugin handle satellites declaring older schema versions?
3. Health-check protocol — single endpoint or capability-specific checks?
4. Discovery — does this plugin support mDNS auto-discovery (D6 roadmap item: `SANE_HUB_DISCOVERY=mdns`), or stay config-driven for v1?
5. Manifest field for declaring hub-install-only constraint — pending S0003.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
