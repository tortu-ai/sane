# api-key-connect

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/api-key-connect/` is the **default API-key capability plugin** locked in by triage decision D12. The companion to `plugins/oauth-connect/` — same modality-grouped pattern, different auth method. Providers that authenticate via a single secret (personal access token, API key, secret bearer token) live in this plugin as target adapters.

Like oauth-connect, this plugin relies on the substrate's `connections/` Fernet primitives for actual credential storage. It owns the API-key-specific machinery: secret validation, format guards, scope checks where applicable.

## What it does

- Fulfills sane-core's `api-key-connect-socket` — provider-agnostic API-key credential lifecycle
- Ships **target adapters** for common API-key providers:
  - **GitHub PAT** — Personal Access Tokens (fine-grained or classic), scope enforcement
  - **WordPress API key** — Application Passwords + REST API
  - **Stripe API** — secret keys (test + live), publishable key sibling
  - **Generic API key** — for any service that takes a single bearer/header token (configurable header name, prefix)
- Stores secrets via substrate's `connections/` Fernet primitives
- Provides setup UI: per-target token-paste, optional one-time validation call, redacted display
- Surfaces secret status (validated / unverified / known-bad) to consumer plugins

## Architecture

**Socket**: `api-key-connect` (planned in sane-core/services/sockets/connections/api-key/) — not yet defined in sane-core
**Auto-install**: yes
**Hub-install-only**: no

```
api-key-connect/
├── adapters/
│   ├── github_pat.py
│   ├── wordpress.py
│   ├── stripe.py
│   └── generic_api_key.py
├── validators/           # per-target test-connection logic
├── sane-plugin.json
├── ui/
└── README.md
```

## Source references

- `sane-core/backend/app/connections/crypto.py` — Fernet primitives (substrate).
- `sane-core/backend/app/connections/service.py` — base CRUD.
- `sane-core/backend/app/connections/providers/` — currently empty; this plugin fills the API-key slot.
- `sane-core/KICKOFF.md` Phase 2 — Connections Hub design context.
- Triage decision **D12** — modality-grouped connection plugins.
- Triage decision **D9** — connections three-way split.

## Open questions for the Spec-Kit run

1. Should the plugin attempt validation on save (one API call) or store unverified and let consumers fail late?
2. Per-target capability declaration — does GitHub PAT advertise its detected scopes so downstream plugins can refuse to install when scopes are missing?
3. Rotation reminders — does this plugin track key-age and surface "consider rotating" UI, or stay passive?
4. How does this plugin coexist with `plugins/cloud-storage-connect/` for providers like R2 that use API keys (does R2 live there or here)?
5. Per-target manifest declaration — pending S0004.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
