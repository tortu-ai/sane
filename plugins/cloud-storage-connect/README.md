# cloud-storage-connect

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/cloud-storage-connect/` is a **capability plugin for cloud storage destinations**, following the same pattern as `plugins/oauth-connect/`, `plugins/api-key-connect/`, and `plugins/blog-publish/`: one plugin per modality (cloud storage), many target adapters inside. Mentioned in the triage v2 working notes (under D12) and explicitly listed in the current sane-plugins README's planned-companions table.

Storage targets typically use a mix of OAuth (Google Drive, Dropbox) and API keys (S3, R2), so this plugin coordinates with both `plugins/oauth-connect/` and `plugins/api-key-connect/` for credential storage — it doesn't reimplement either.

## What it does

- Ships **target adapters** for cloud storage providers:
  - **S3** (and S3-compatible: MinIO, Backblaze B2, etc.) — API key + secret
  - **Google Drive** — OAuth via `plugins/oauth-connect/` Google target
  - **Dropbox** — OAuth via `plugins/oauth-connect/` Dropbox target
  - **R2** (Cloudflare) — API key + secret
- Provides a common storage interface: `put(key, bytes)`, `get(key)`, `list(prefix)`, `delete(key)`, `signed_url(key)`
- Surfaces capability flags per target (signed URL support, server-side encryption, multipart upload, etc.)
- Provides setup UI per target (bucket / drive picker, region selection, test-write)

## Architecture

**Socket**: none directly — registers as a target consumer for plugins that need offsite storage (opt-in)
**Auto-install**: no — opt-in (most Sane apps default to local storage)
**Hub-install-only**: no

```
cloud-storage-connect/
├── adapters/
│   ├── s3.py
│   ├── google_drive.py
│   ├── dropbox.py
│   └── r2.py
├── interface.py          # the common storage ABC
├── sane-plugin.json
├── ui/                   # per-target setup pages
└── README.md
```

Greenfield — no current sane-core implementation. The shape mirrors the established capability-plugin pattern.

## Source references

- Triage decision **D12** (working notes) — listed `cloud-storage-connect` as a parallel example to oauth-connect / api-key-connect for "modality-grouped connection plugins."
- `sane-plugins/README.md` planned-companions table — explicit listing of S3 / Google Drive / Dropbox / R2 as the initial target set.
- No existing backend code — fully greenfield.

## Open questions for the Spec-Kit run

1. Does this plugin provide a `core`-style socket (so other plugins can declare a hard dependency on "some storage backend" without picking a specific provider), or stay companion-only and require consumers to discover its targets?
2. Storage abstraction granularity — bytes-in-bytes-out only, or higher-level "files" + "folders" semantics?
3. Server-side encryption — operator-managed keys or provider-managed?
4. Signed URL TTL defaults + per-target capability declaration?
5. Coordination with `plugins/ledger/` for receipt storage (receipts likely belong in cloud storage for durability)?
6. Manifest shape for declaring "this plugin contributes targets for these consumers" — pending S0004.

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
