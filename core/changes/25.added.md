**Costs plugin** (`plugins/costs`, `sane-plugin-costs` 0.1.0, opt-in): an app
declares its fixed costs under `[[tool.sane.costs.fixed]]` in its
`pyproject.toml`, checked at startup, and `GET /api/v1/plugins/costs` serves
them with a monthly total per currency to app-owned service keys that carry
the new `costs.read` permission. No table, no browser access.
