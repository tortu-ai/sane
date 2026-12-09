# Conformance — sane-plugin-example-widget

This plugin is **conformant by construction** against the
[Sane Conformance Contract](https://github.com/tortu-community/sane) (Axis A + Axis B)
and Constitution §VI rule 7. Keep it that way as you replace the stub. Crucible
(the D binding) enforces every rule below as a build-failing gate — this is the
map of what it checks.

## Axis A — capability access ("no shadow toolset")

### A2 — you ARE a registered plugin

The single `[project.entry-points."sane.plugins"]` line in `pyproject.toml` is
your registration:

```toml
[project.entry-points."sane.plugins"]
example-widget = "sane_plugin_example_widget.plugin:ExampleWidgetPlugin"
```

The plugin host discovers you via `importlib.metadata`, gates you by the
consuming app's `[tool.sane.plugins]` pin table, and introspects
`ExampleWidgetPlugin` to build the public manifest served at
`GET /api/v1/plugins`. Delete this line and you become a **rogue process the
substrate cannot see** — an A2 violation. Never inline a capability into app
code; build it here instead.

**Manifest shape** (what the host reads off the class — `BasePlugin` ClassVars):

| Field | Meaning |
|---|---|
| `id` | stable lowercase-kebab id — MUST equal the entry-point name |
| `name` / `version` / `description` | human-facing manifest fields |
| `targets: list[TargetDescriptor]` | destinations/sources you expose (ADR_S0004) |
| `fulfills: list[SocketBinding]` | the sockets you fulfill — how the host wires you (ADR_S0003) |
| `nav` / `api_router` / `api_prefix` | optional sidebar + host-mounted routes |

### A1 — no shadow implementation

Do NOT re-implement a capability the substrate already sockets
(`auth`, `tenancy`, `personas`, `connections`, `registry`, `plugin-host`,
`theming`, `workspace`, `network-topology`, `llm`, `data-storage`, `publish`,
`aggregate`, `app-registry`). Consume the substrate socket instead. A local
re-implementation of a catalog capability is a shadow implementation → RED.

### A3 — public menu, locked kitchen

- **Public API:** `sane_plugin_example_widget/__init__.py` — its `__all__` is the only
  surface consumers may import. Publish your verbs there.
- **Private internals:** any module whose name starts with `_` (e.g.
  `_internal.py`). An outside import of `sane_plugin_example_widget._internal` — or of any
  substrate service's non-public path — is an A3 violation → RED.
- Importing another plugin's *published public API* is fine (that's the menu).

## Axis B — trust-boundary crossings ("no side-hatch")

### B3 — inherit the gate, never author your own

Every crossing of a trust boundary goes through the **substrate-owned gate**
you inherit — you never author your own:

| Boundary | Use (inherit) | Never author |
|---|---|---|
| Persistence | sane-core's ORM / session dependency | raw SQL, your own DB client |
| Render / response | `from sane_core.render import SafeHtml, render_html` | your own HTML sanitizer |
| Secrets | the `FulfillerContext` the host hands you at dispatch | reading credentials/`op://` yourself |
| Network egress | the sanctioned client (`http_client` in `FulfillerContext`) | your own un-vetted egress client |

The stub `ExampleWidgetAdapter` takes `credentials` + `http_client` from the
substrate and never opens its own — copy that discipline.

## The conformance test is the proof

`tests/test_conformance.py` runs sane-core's own `assert_fulfills` against your
adapter and the real socket Protocol — signatures included, not just method
presence. It is green out of the box. Keep it green: it is the machine-checkable
statement that you fulfill the socket you claim.
