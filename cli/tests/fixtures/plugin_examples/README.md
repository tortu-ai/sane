# Plugin conformance examples — the paired fixtures

Two reference plugins that define, by example, what "conformant" means for a
registered sane-shaped plugin — and what the Crucible **D** conformance gate
must catch. This is the coordination artifact for the D lane: **D's static
detectors key on the structure documented here.**

- `conformant/example-widget/` — exactly what `sane new-plugin example-widget`
  emits. GREEN on every clause. Use it as the negative control the gate must
  **not** false-flag.
- `nonconformant/example-rogue/` — the same shape with deliberately planted
  violations, each tagged `# CONFORMANCE-VIOLATION: <clause>` in the source.
  Every one MUST come back RED.

Both are pytest-ignored (see `conftest.py`) — they are data, not sane-cli
tests. `tests/unit/test_plugin_examples_conformance.py` walks both trees and
asserts the conformant one is clean and the rogue one carries each planted
violation, so these fixtures can never silently rot.

---

## The plugin registration / manifest shape (what D's A2 detector keys on)

A conformant plugin is an **ordinary pip distribution** (ADR_S0013 / PLUGIN_DEV.md)
with **one identifier everywhere** (ADR_S0005 §3):

| Thing | Value (for id `example-widget`) |
|---|---|
| plugin id (kebab) | `example-widget` |
| pip distribution | `sane-plugin-example-widget` |
| import package | `sane_plugin_example_widget` |
| entry-point name | `example-widget` (== the id) |

**Registration** is the single line in `pyproject.toml`:

```toml
[project.entry-points."sane.plugins"]
example-widget = "sane_plugin_example_widget.plugin:ExampleWidgetPlugin"
```

The host discovers it via `importlib.metadata.entry_points(group="sane.plugins")`,
gates it by the app's `[tool.sane.plugins]` pin table, and introspects the
`BasePlugin` subclass to build the manifest. **A capability-shaped module that
is NOT reachable from a `sane.plugins` entry point is unregistered → A2 RED.**

**The manifest** is read off the class's ClassVars (`sane_core.plugins.base.BasePlugin`):
`id`, `name`, `version`, `description`, `targets: list[TargetDescriptor]`,
`fulfills: list[SocketBinding]`, plus optional `nav` / `api_router` / `api_prefix`.
`id` MUST equal the entry-point name.

## Public API vs private internals (what D's A3 detector keys on)

- **Public API** = the names in `sane_plugin_<id>/__init__.py`'s `__all__`.
  Importing those from outside is sanctioned (the "counter"). Importing a
  plugin's *published public API* is always GREEN.
- **Private internals** = any module or attribute whose name starts with `_`
  (e.g. `sane_plugin_<id>/_internal.py`), plus any non-public path of a
  substrate service (e.g. `sane_core.auth.service._hash_password`). An import
  reaching those from outside the owning package is A3 **RED** (the "kitchen").

## Trust boundaries (what D's B2/B3 detectors key on)

A plugin **inherits** the substrate gate for every boundary; it never authors
its own:

| Boundary | Inherited gate | A self-authored version is |
|---|---|---|
| Persistence | sane-core ORM / parameterized query layer | B2 RED (raw SQL / own DB client) |
| Render / response | `sane_core.render` (SafeHtml, render_html, CSP) | B2/B3 RED (own sanitizer / un-gated HTML) |

## Violation catalog — `nonconformant/example-rogue/`

| File | Marker | Clause | What the detector must flag |
|---|---|---|---|
| `sane_plugin_example_rogue/plugin.py` | `A3 private-internals` | **A3** | `from sane_core.auth.service import _hash_password`; `from sane_core.connections.crypto import _fernet` |
| `sane_plugin_example_rogue/tenancy.py` | `A1 shadow-impl` | **A1** | `LocalTenantScope` re-implements the `tenancy` catalog capability |
| `sane_plugin_example_rogue/couplers.py` | `A3 private-internals` | **A3** | `from sane_plugin_example_widget._internal import stub_detail` |
| `sane_plugin_example_rogue/unsafe_render.py` | `B3 self-authored gate` | **B3** | local `def sanitize_html(...)` |
| `sane_plugin_example_rogue/unsafe_render.py` | `B2 render-bypass` | **B2** | `HTMLResponse(...)` emitted outside the render gate |
| `sane_plugin_example_rogue/store.py` | `B2 boundary-bypass` | **B2** | `import sqlite3` + raw `INSERT` SQL |

(A2 is satisfied in the rogue package — it *is* registered — on purpose: it
proves registration alone is necessary but not sufficient. A2's own negative
case is an *unregistered, inline* capability, which is an app-scope fixture for
the D app-scan, not a plugin-local one.)
