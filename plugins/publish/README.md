# publish

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/publish/` is the **default publish-socket fulfiller** — the fan-out engine that pushes content to multiple destinations in parallel. Locked in by triage decision D7, which split the original `services/network/hub-and-spoke/hub/` proposal into three separate hub-side plugins: `plugins/publish/`, `plugins/aggregate/`, and `plugins/app-registry/`. Each fulfills its own socket; each is **hub-install-only** (loaded only when the substrate runs in hub mode via `SANE_HUB_ENABLED=true`).

The fan-out pattern: operator publishes a piece of content → publish-socket dispatches to N destinations (Tier 3 platform Connections + Tier 1/2 RegisteredApp satellites) in parallel via `asyncio.gather` → per-destination outcomes recorded so one slow destination never blocks the others.

## What it does

- Fulfills sane-core's `publish-socket` — the abstract "fan content out to many destinations" contract
- Provides the **fan-out engine** (current `sane-core/backend/app/workspace/publisher.py`):
  - Parallel dispatch via `asyncio.gather` with a per-call timeout (currently 15s)
  - Per-destination try/except so one failure never blocks others
  - Records `PublicationAttempt` rows for dashboard surfacing (succeeded / failed / skipped + detail)
- Handles **two destination shapes**:
  - **Tier 3 Connections** — uses platform adapters from capability plugins (`plugins/blog-publish/`, future social plugins) with credentials decrypted via substrate `connections/` Fernet
  - **Tier 1 / Tier 2 RegisteredApps** — POSTs to the satellite's `/api/v1/helm/content` (or whatever path the manifest advertises)
- Translates internal `Post` rows into the adapter input shape (`HelmContent`)
- Logs fan-out summaries for operator visibility

## Architecture

**Socket**: `core/publish` — defined in sane-core today (`sane_core/plugins/sockets/publish.py`)
**Auto-install**: yes — but conditional on hub mode
**Hub-install-only**: **YES** — loaded only when `SANE_HUB_ENABLED=true`. Spokes never install this.

```
publish/
├── engine.py             # fan-out via asyncio.gather (port of publisher.py)
├── tier3_dispatch.py     # Connection-backed dispatches via platform adapters
├── tier12_dispatch.py    # RegisteredApp-backed dispatches via Helm App Contract POST
├── models.py             # PublicationAttempt + PublicationStatus
├── sane-plugin.json
└── README.md
```

This plugin **does not** own the platform adapters themselves — those live in capability plugins like `plugins/blog-publish/`. Publish dispatches *to* them.

## Source references

- `sane-core/backend/app/workspace/publisher.py` — the canonical fan-out implementation that becomes this plugin's engine. Note: 207 LOC, asyncio.gather pattern, two destination shapes (Connection vs. RegisteredApp), per-attempt outcome recording.
- `sane-core/backend/app/workspace/models.py` — `PublicationAttempt` + `PublicationStatus` ORM definitions move with the engine.
- `sane-core/KICKOFF.md` Phase 3 — Workspace + Publisher fan-out design context.
- Triage decision **D7** — separate plugins: `plugins/publish/`, `plugins/aggregate/`, `plugins/app-registry/` (Doug's clarification — NOT one plugin).
- Triage decision **D9** — connections/ split; hub-delegation logic potentially routes through this plugin or a separate hub-credentials plugin.

## Open questions for the Spec-Kit run

1. Does publish own delegated-token issuance (handing satellites a scoped credential to reach upstream APIs), or is that a separate "hub-credentials" plugin per D9?
2. How does publish surface dispatch retry policy (single attempt, exponential backoff, dead-letter queue)?
3. Schedule-publish support — does this plugin own scheduled fan-out, or is scheduling a separate concern?
4. How is the destination set determined (caller passes resolved Connections + RegisteredApps, or publish queries them itself)?
5. Manifest field for declaring hub-install-only constraint — pending S0003.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
