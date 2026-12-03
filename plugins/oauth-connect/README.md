# oauth-connect

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/oauth-connect/` is the **default OAuth capability plugin** locked in by triage decision D12. Connection providers are organized **by modality** (auth method) rather than per-platform: OAuth providers go in this plugin; API-key providers go in `plugins/api-key-connect/`. Users install the plugin once and enable the specific OAuth targets they need.

The substrate's `connections/` module keeps the Fernet-encrypted credential primitives (the "safe" — encrypt, decrypt, store, base CRUD). This plugin owns the OAuth-specific machinery: provider flows, callback handlers, scope management, refresh logic.

## What it does

- Fulfills sane-core's `oauth-connect-socket` — provider-agnostic OAuth credential lifecycle (initiate flow → store tokens → refresh → revoke)
- Ships **target adapters** for common OAuth providers:
  - **Google OAuth** — Gmail, Drive, Calendar scopes
  - **Apple Sign-In** — Sign in with Apple
  - **GitHub OAuth** — repo / user / org scopes
  - **Generic OAuth 2.0** — for any provider following the OAuth 2.0 spec (configurable endpoints, scopes)
  - **Generic OIDC** — for any provider following OpenID Connect
- Stores credentials via substrate's `connections/` Fernet primitives (does NOT reimplement encryption)
- Provides setup UI for each target adapter (redirect URI configuration, scope picker, test-connection)
- Surfaces token status (valid / expired / refresh-needed) to consumer plugins

## Architecture

**Socket**: `oauth-connect` (planned in sane-core/services/sockets/connections/oauth/) — not yet defined in sane-core
**Auto-install**: yes — most Sane apps need at least one OAuth target
**Hub-install-only**: no — runs on any node

```
oauth-connect/
├── adapters/
│   ├── google.py
│   ├── apple.py
│   ├── github.py
│   ├── generic_oauth2.py
│   └── generic_oidc.py
├── flows/                # shared OAuth machinery (PKCE, state, callbacks)
├── sane-plugin.json
├── ui/                   # per-target setup pages
└── README.md
```

This plugin extracts the **Tier 3 OAuth providers** from sane-core's currently-empty `connections/providers/` directory. The substrate keeps Fernet primitives + delegated-token primitives + base CRUD; this plugin adds the OAuth-flavored provider integrations.

## Source references

- `sane-core/backend/app/connections/crypto.py` — Fernet encryption primitives (stays in substrate; this plugin calls them).
- `sane-core/backend/app/connections/tokens.py` — delegated-token primitives (substrate).
- `sane-core/backend/app/connections/service.py` — base CRUD this plugin's adapters extend.
- `sane-core/backend/app/connections/providers/` — currently empty; this plugin is what fills the OAuth slot.
- `sane-core/KICKOFF.md` Phase 2 — Connections Hub design context.
- Triage decision **D12** — modality-grouped connection plugins (`plugins/oauth-connect/` + `plugins/api-key-connect/` + `plugins/cloud-storage-connect/`).
- Triage decision **D9** — connections three-way split (Fernet primitives stay substrate; provider integrations become plugins).

## Open questions for the Spec-Kit run

1. Does the plugin own its own DB tables for OAuth-specific state (refresh tokens, scope grants, last-refreshed-at), or extend the substrate Connection model?
2. PKCE-by-default or opt-in?
3. How does the plugin surface OAuth callback URLs to operators given Sane apps may run at custom `<prefix>.localhost` URLs per the dev-server-config spec?
4. Token refresh strategy — background poller, on-demand at consumer call-time, or hybrid?
5. Per-target manifest declaration — pending S0004.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
