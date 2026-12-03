# sp-socials (formerly 78V-socials)

> **Migrated 2026-06-10** from `Tortu-Sane/sp-socials` (originally `78-Ventures-LLC/78V-socials`) into the `sane-plugins/` monorepo. The original repo has been archived; this is the canonical home going forward. Naming TBD — likely renames to a final `sp-` plugin id once the plugin loader contract lands (S0002).

---

# socials

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`). The existing `initial_idea.md` and shape are preserved unmodified for now.

## What this plugin is

`plugins/socials/` is the 78 Ventures social media lifecycle management tool. It covers the full account → content → curation → archive → mothball lifecycle across multiple brands and personas. It pre-dates the Sane substrate; the eventual integration story (capability plugin? target adapters per platform? consumer of `plugins/publish/`?) gets resolved during `/specify`.

When this lands as a fully-shaped Sane plugin, it will likely follow the same modality-grouped pattern as `plugins/blog-publish/`: one plugin per modality (social-media), many target adapters inside (X/Twitter, LinkedIn, Bluesky, Mastodon, Threads, Instagram, etc.). It would dispatch through `plugins/publish/` for posting and through `plugins/aggregate/` for reach/engagement analytics.

## What it does (current pre-Sane shape)

- **Account creation** workflows
- **Content management** across multiple brands + personas
- **Curation** — content selection, scheduling, approval
- **Archive** — historical content preservation
- **Mothball** — graceful account deprecation flows
- Multi-brand + multi-persona organization

## Architecture

**Socket**: none yet — pending design pass for the eventual Sane shape (likely registers target adapters with `plugins/publish/` and `plugins/aggregate/`) (opt-in)
**Auto-install**: no — opt-in
**Hub-install-only**: no

Current layout (preserved from pre-migration):

```
plugins/socials/
├── initial_idea.md       # 78V-internal scoping notes
└── README.md             # this file
```

A future restructure (driven by `/specify`) will likely add:

```
plugins/socials/
├── adapters/
│   ├── x.py
│   ├── linkedin.py
│   ├── bluesky.py
│   └── ...
├── lifecycle/            # account / content / archive / mothball workflows
├── sane-plugin.json
├── ui/
└── ...
```

## Source references

- `plugins/socials/initial_idea.md` — internal 78V scoping notes.
- `78V-personas` (private 78V repo) — voice and identity profiles dependency mentioned in pre-migration README.
- A shared tools library (retired with the old harvester plugin) — former dependency.
- Triage decision **D10** — modality-grouped capability plugins (blog-publish as the canonical example; socials would follow the same pattern).

## Open questions for the Spec-Kit run

1. Does socials end up as a capability plugin with per-platform target adapters (mirroring `plugins/blog-publish/`), or as a separate plugin per platform (X-specific, LinkedIn-specific, etc.)?
2. Does it consume `plugins/publish/` and `plugins/aggregate/` like blog-publish, or own its own fan-out + analytics?
3. Brand + persona modeling — does this stay socials-specific, or does Sane substrate end up offering a generic "identity / persona" primitive that multiple plugins consume?
4. Archive + mothball workflows — single-tenant per brand, or a shared archive across all socials targets?
5. How do dependencies on private 78V repos (`78V-personas`) get handled in a public-plugin context — extract the persona primitive into Sane, or keep socials private until the dependency is resolved?

## Roadmap context

This plugin pre-dates the Sane substrate; it landed in the sane-plugins monorepo on 2026-06-10 as part of the deprecation of standalone `sp-*` repos. Its eventual shape gets resolved during the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)

## Status

**Lifecycle**: Incubation
