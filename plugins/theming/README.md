# theming

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/theming/` is the **default theming capability plugin** locked in by triage decisions D11 + D18. It fulfills sane-core's `theming-socket` — the contract for managing themes (CRUD, activation, token injection) and generating new ones from natural-language descriptions. D11 collapsed the previously-separate **Design Agent** into this plugin as an **LLM-driven target adapter** for theme generation, so theming ships one canonical plugin instead of two (theming + design-agent) loosely coupled at the substrate level.

This is the capability-plugin-with-target-adapters pattern in action: one plugin (theming), one socket (theming-socket), multiple targets (preset library, LLM-driven Design Agent, future Figma importer, etc.). The user picks which targets to enable; the substrate stays target-agnostic.

## What it does

- Fulfills sane-core's `theming-socket` — theme model + CRUD + per-user default seeding + active-theme injection via CSS custom properties
- Ships the **Themes management UI** (the substrate's `app/(app)/themes` page becomes this plugin's UI)
- Ships **target adapters** for theme generation / sourcing:
  - **Design Agent** (LLM-driven) — natural-language → `ThemeTokensProposal` via PydanticAI, calling whichever LLM target is configured through `plugins/lumen/`. Returns OKLCH color tokens, surface tokens, semantic tokens, viz palette tokens.
  - **Preset gallery** (future) — curated theme presets the operator can pick from without invoking an LLM
  - **Figma import** (future) — import theme tokens from a Figma file
- Ships the **Design Agent chat UI** (the substrate's `app/(app)/design-agent` page becomes part of this plugin's UI surface per D18)

## Architecture

**Socket**: `theming` (planned in sane-core/services/sockets/theming/) — not yet defined in sane-core
**Auto-install**: yes — every Sane app needs theme management
**Hub-install-only**: no

```
theming/
├── adapters/
│   ├── design_agent.py     # LLM-driven theme generation (PydanticAI)
│   ├── preset_gallery.py   # future
│   └── figma_import.py     # future
├── service.py              # theme CRUD + activation
├── models.py               # Theme model (ports sane-core/app/themes/)
├── sane-plugin.json
├── ui/
│   ├── themes/             # /themes management page
│   └── design-agent/       # /design-agent chat page
└── README.md
```

The Design Agent target depends on `plugins/lumen/` for LLM provider routing — theming doesn't ship its own model abstraction; it calls Lumen's socket.

## Local-first principle

Theme generation has a local-vs-cloud choice when the operator picks the LLM target. The setup flow defaults to local with a value-prop one-liner per S0004:

```
Where should Design Agent run?

  ▸ Local LLM (recommended for privacy + offline use)
    Your theme prompts stay on your machine. Slower iteration, smaller models.

  ▸ Cloud LLM (recommended for higher-fidelity theme proposals)
    Better aesthetic understanding from frontier models. Prompts sent to provider.
```

This choice is delegated to `plugins/lumen/` — theming doesn't reimplement the flow.

## Source references

- `sane-core/backend/app/plugins/builtin/design_agent.py` — current Design Agent implementation (PydanticAI agent + ThemeTokensProposal output schema + structured prompt). Moves into `theming/adapters/design_agent.py`.
- `sane-core/backend/app/plugins/builtin/design_agent_router.py` — current router; moves alongside.
- `sane-core/backend/app/themes/` — theme model + CRUD + activation + per-user default seeding. Whole module moves into this plugin.
- `sane-core/frontend/app/(app)/themes/` — themes management UI.
- `sane-core/frontend/app/(app)/design-agent/` — Design Agent chat UI.
- Triage decision **D11** — collapse Design Agent into theming as an LLM-driven target adapter.
- Triage decision **D18** — theming plugin ships Design Agent backend + chat UI together.

## Open questions for the Spec-Kit run

1. Does theming own theme tables in its own migration head, or stay on a substrate-locked schema per the A+C Alembic hybrid (D19)?
2. Should `plugins/lumen/` be a hard dependency of theming, or should theming gracefully degrade to preset-only when no LLM target is configured?
3. How does theming register its UI routes with the substrate's `(app)` group given the route ownership change in D14?
4. Manifest shape for declaring "this plugin ships these target adapters" — pending S0004.
5. Does the theme model move 1:1 from substrate, or get reshaped to support multi-target sourcing (e.g., a "source: preset|llm|figma" column)?

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is the **first planned extraction** per roadmap item #5 — validates the socket + target-adapter pattern under a well-tested codepath. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
