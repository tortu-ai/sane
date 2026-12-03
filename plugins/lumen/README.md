# lumen

> **Status**: STUB. README is the canonical pre-spec reference; full design lands when this plugin goes through Spec-Kit (`/specify`).

## What this plugin is

`plugins/lumen/` is the **default LLM provider capability plugin** locked in by triage decision D13. The substrate (sane-core) defines a socket only — no LLM circuitry is built into substrate code. The Lumen plugin owns the abstraction layer (a unified LLM call interface) **and** the target adapters for specific providers (local servers + cloud APIs). Other plugins (e.g., `plugins/theming/`'s Design Agent target) call Lumen's socket without knowing which provider is configured.

The name **Lumen** was locked 2026-06-11 from Latin *lumen* ("light") and the SI unit of luminous flux — the plugin "sheds light" on prompts via a generative source. It replaced the placeholder `llm-connect` name from earlier triage drafts.

## What it does

- Fulfills sane-core's `llm-provider-socket` — the unified call interface other plugins invoke without knowing the target
- Ships **target adapters** for LLM providers, grouped by hosting modality:
  - **Local servers** (the local-first defaults):
    - **oMLX** — Apple Silicon MLX-backed local server (the active 78V default at `localhost:8000/v1`)
    - **Ollama** — cross-platform local LLM runtime
    - **LM Studio** — GUI-driven local model host with OpenAI-compatible endpoint
    - **Goose** — local LLM runtime (active 78V kaminari profile consumer)
  - **Cloud APIs** (opt-in with explicit trust-the-provider trade-off):
    - **Anthropic API** (Claude family)
    - **OpenAI API** (GPT family)
    - **Hugging Face Inference** (open-model hosted inference)
- Provides the **LLM-Connect setup UX**: a cloud-vs-local first prompt with value-prop one-liners at every binary decision point (locked design principle, S0004)
- Lets the operator configure multiple targets and route them to different consumers (e.g., a local model for Design Agent, a cloud model for a heavier analysis plugin)

## Architecture

**Socket**: `llm-provider` (planned in sane-core/services/sockets/llm/) — not yet defined in sane-core
**Auto-install**: yes — most plugins need LLM access; substrate ships zero providers by default
**Hub-install-only**: no — runs on any node

```
lumen/
├── adapters/
│   ├── local/
│   │   ├── omlx.py
│   │   ├── ollama.py
│   │   ├── lm_studio.py
│   │   └── goose.py
│   └── cloud/
│       ├── anthropic.py
│       ├── openai.py
│       └── huggingface.py
├── abstraction.py        # the unified call interface (PydanticAI-shaped)
├── sane-plugin.json
├── ui/                   # cloud-vs-local setup flow, per-target config
└── README.md
```

The current `sane-core/backend/app/plugins/builtin/design_agent.py` uses PydanticAI's `Agent` directly with provider strings like `"anthropic:claude-sonnet-4-20250514"`. Lumen extracts that abstraction so callers no longer hardcode provider/model strings — they ask Lumen for an agent and get one backed by whatever target the operator configured.

## Local-first principle

This is **the canonical example** of the local-first principle locked in S0004. Lumen's setup flow always asks the local-vs-cloud question first with the standard value-prop one-liner pair:

```
Where do you want your model to live?

  ▸ Local (recommended for privacy + security)
    Your data stays on your machine. No third-party services involved.
    Lumen will scan for oMLX, Ollama, LM Studio, or Goose on your network.

  ▸ Cloud (recommended for scale + frontier model access)
    Higher quality models, faster responses. Requires you to trust a provider with your prompts.
    Bring an API key for Anthropic, OpenAI, or Hugging Face.
```

The local branch defaults to scanning `localhost:8000/v1` (the 78V oMLX default) plus standard Ollama / LM Studio ports. The cloud branch routes to API-key-connect for credential storage.

## Source references

- `sane-core/backend/app/plugins/builtin/design_agent.py` — current PydanticAI integration; `_DEFAULT_MODELS` dict and `get_model_name()` function are the seeds of Lumen's abstraction.
- `sane-core/backend/app/config.py` — `model_provider` + `model_name` settings show the current per-provider config approach Lumen replaces.
- `sane-core/KICKOFF.md` — original Phase 2 connections design that informs Lumen's credential storage handoff to `plugins/api-key-connect/`.
- Triage decision **D13** — substrate has socket only; plugin owns abstraction + adapters; **local-first UX with value-prop one-liners**.
- Naming lock: **Lumen** (2026-06-11, Latin *lumen* "light" / SI unit of luminous flux).
- An OpenAI-compatible local server (for example oMLX at `localhost:8000/v1`) is the reference local target.

## Open questions for the Spec-Kit run

1. Does Lumen own the unified abstraction as a hard dependency (other plugins import from `lumen.abstraction`), or does sane-core ship a thin socket interface that Lumen happens to implement?
2. Routing policy — does the operator configure routing per-consumer (Design Agent uses target A, other plugin uses target B), per-call (caller specifies), or just a global default?
3. How does Lumen surface local-LLM discovery (port scanning, mDNS, manual entry) without being intrusive?
4. Streaming vs. non-streaming — does Lumen require streaming support from every target adapter, or graceful degradation?
5. Token / cost accounting — does Lumen ship a usage tracker out of the box, or defer to a separate observability plugin?
6. Embedding generation (for `plugins/factory/` semantic search) — is that a separate socket Lumen also implements, or a producer that delegates to a specialized plugin?

## Roadmap context

This plugin extracts during the deconflation work codified in the 2026-06-10 MVP Readiness Assessment. It is **not** part of v0.1.0 of sane-core — it lands as part of the post-MVP extraction roadmap. References:

- [Sane_Core_MVP_Readiness_Assessment_260610.md](../../../sane-dev/_research/Sane_Core_MVP_Readiness_Assessment_260610.md)
- [Sane_Core_Triage_v1_Response_260611.md](../../../sane-dev/_research/Sane_Core_Triage_v1_Response_260611.md)
