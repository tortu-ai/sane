# sane-plugin-example-widget

Example Widget — a registered Sane plugin, scaffolded by
[sane-cli](https://github.com/tortu-community/sane/tree/main/cli) `new-plugin` against
[sane-core](https://github.com/tortu-community/sane/tree/main/core) 1.0.0.

| | |
|---|---|
| Plugin id | `example-widget` |
| Distribution | `sane-plugin-example-widget` |
| Import package | `sane_plugin_example_widget` |
| Entry point | `[sane.plugins] example-widget = sane_plugin_example_widget.plugin:ExampleWidgetPlugin` |
| Substrate pin | `sane-core>=1.0.0,<2` |

This package is **conformant by construction** — see [CONFORMANCE.md](./CONFORMANCE.md).

## Layout

```
sane_plugin_example_widget/
  __init__.py     PUBLIC API surface — the only names consumers may import
  plugin.py       the registered BasePlugin subclass (entry-point target)
  adapters.py     the socket fulfiller(s) — verified by tests/test_conformance.py
  _internal.py    PRIVATE internals — do NOT import from outside this package
tests/
  test_plugin.py       manifest-shape (instantiate the class directly)
  test_conformance.py  assert_fulfills against the substrate socket
```

## Develop

```bash
# Inside the sane-plugins uv workspace (editable sane-core resolves from the
# sibling checkout):
uv sync
uv run --package sane-plugin-example-widget pytest
```

## Consume (app operator)

Two steps — installed ≠ active (ADR_S0013):

```toml
# app backend/pyproject.toml
[tool.sane.plugins]
"sane-plugin-example-widget" = "0.1.0"
```

```bash
uv add sane-plugin-example-widget==0.1.0
```

---

*A Sane Build.*
