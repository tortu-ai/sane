# costs

**Socket**: none (opt-in)
**Package**: `sane-plugin-costs` 0.1.0, entry point `costs`
**Licence**: Apache-2.0

An opt-in plugin that lets an app say what it costs to run. The app declares
its fixed costs (hosting, database, domain, subscriptions) in its own
`pyproject.toml`; the plugin reads them at startup and serves them, with a
monthly total per currency, through one read-only API that needs a service
key.

Sane is a framework only: it watches no bills and calls no provider. The
numbers are exactly what the app declares. A dashboard such as Helm reads
them from each app with that app's own key.

## Turn it on

1. Add the package to the app's backend dependencies (in this monorepo it is
   the `plugins/costs` workspace member).
2. Pin it in the app's `pyproject.toml`. The plugin host loads only pinned
   plugins:

   ```toml
   [tool.sane.plugins]
   "sane-plugin-costs" = "0.1.0"
   ```

3. Declare the costs in the same file (below).
4. Issue a service key for each service that reads them (below).

`SANE_PLUGINS_DISABLED=costs` switches it off again without unpinning. A
switched-off plugin is never imported: its route is not mounted (the path
answers 404) and its `costs.read` permission is not registered.

## Declare the costs

Each fixed cost is one `[[tool.sane.costs.fixed]]` entry in the app's
`pyproject.toml`, the file that holds `[tool.sane.plugins]`
(`SANE_PYPROJECT_PATH`, or the nearest `pyproject.toml` with a `[tool.sane]`
table above the working directory):

```toml
[[tool.sane.costs.fixed]]
name = "Database"
provider = "Neon"
amount = 19
currency = "USD"
period = "monthly"
billing_url = "https://console.neon.tech/app/billing"

[[tool.sane.costs.fixed]]
name = "Domain"
provider = "Cloudflare"
amount = 10.44
currency = "USD"
period = "yearly"
note = "bugout.report, renews in March"
```

| Key | Required | Rules |
|---|---|---|
| `name` | yes | 1 to 200 characters; unique in the app (case does not matter) |
| `provider` | yes | the provider or service, 1 to 200 characters |
| `amount` | yes | a number or a numeric string, 0 or more, at most 4 decimal places |
| `currency` | yes | ISO 4217 code (`USD`, `EUR`); lower case is accepted and upper-cased |
| `period` | yes | `monthly` or `yearly` |
| `note` | no | up to 1000 characters |
| `billing_url` | no | the provider's billing page; `https://` only, no user name or password |

Any other key is refused, so a typo can't be skipped silently.

The declaration is read once, when the plugin loads at startup; a change
needs a restart. If it is wrong (bad TOML, a missing or bad field, a
duplicate name), the plugin fails to load: its state on `GET /api/v1/plugins`
is `failed` with the reason, the log has the full message, and its route is
not mounted. The app itself still boots, because Sane's plugin host keeps one
plugin's failure from stopping the app. The message names the file and every
bad field:

```
CostsDeclarationError: costs: the declaration in /srv/bugout/pyproject.toml is
invalid: fixed.0.amount: Input should be greater than or equal to 0
```

No `[tool.sane.costs]` table declares no costs (logged as a warning).

## Issue a key per service

The route takes a Sane service key that carries `costs.read`, sent as
`Authorization: Bearer sane_...`. Signed-in browser sessions are not
accepted. Give every service that reads the costs its own app-owned key, so
each one can be revoked on its own. A group's key is refused even with
`costs.read`, because the costs are the app's, not one group's.

Sane has no screen or command for issuing keys yet; do it from a script that
runs with the app's database, after the plugin is imported (importing it
registers `costs.read`; `register_costs_permission()` does the same):

```python
from sane_core.service_keys import ServiceKeyOwner, issue_service_key
from sane_plugin_costs import COSTS_READ, register_costs_permission

register_costs_permission()
issued = await issue_service_key(
    db,
    owner=ServiceKeyOwner.app("helm"),  # the service that will call
    name="Helm reads costs",
    permissions=[COSTS_READ],
)
await db.commit()
print(issued.raw_key)  # shown once; only its hash is stored
```

Keep the raw key in the calling service's secrets, never in a repository.

## The API

`GET /api/v1/plugins/costs`, read-only, `Cache-Control: no-store`.

```bash
curl -H "Authorization: Bearer $BUGOUT_COSTS_KEY" https://bugout.report/api/v1/plugins/costs
```

```json
{
  "fixed": [
    {
      "name": "Database",
      "provider": "Neon",
      "amount": "19",
      "currency": "USD",
      "period": "monthly",
      "monthly_amount": "19.00",
      "note": null,
      "billing_url": "https://console.neon.tech/app/billing"
    },
    {
      "name": "Domain",
      "provider": "Cloudflare",
      "amount": "10.44",
      "currency": "USD",
      "period": "yearly",
      "monthly_amount": "0.87",
      "note": "bugout.report, renews in March",
      "billing_url": null
    }
  ],
  "monthly_totals": {"USD": "19.87"}
}
```

- Amounts are JSON strings, so they stay exact decimals.
- `monthly_amount` is a yearly amount divided by 12, rounded half up to the
  cent. `monthly_totals` sums the exact monthly amounts per currency and
  rounds once, so it can differ by a cent from the sum of the rounded
  `monthly_amount` values. Currencies are never converted.
- Errors use Sane's `{error, message, hint?, trace_id}` envelope: no key or
  an unknown, revoked or expired key is 401 `service_key_invalid`; a key
  without `costs.read`, or a group's key, is 403 `not_allowed`.

With the tenancy firewall on (`TENANCY_ENABLED=true`), keep
`/api/v1/plugins/costs` out of `TENANCY_SCOPED_PREFIXES` (or, when that list
is empty, add it to `TENANCY_EXEMPT_PREFIXES`): a service key has no
signed-in persona.

## Limits in this version

- Fixed costs only, monthly or yearly. Usage-based costs, currency
  conversion and history are not covered.
- No database table: the declaration is the only store.

## Tests

```bash
cd plugins/costs
uv sync --package sane-plugin-costs
uv run --package sane-plugin-costs pytest --cov=sane_plugin_costs
```

The route tests load the plugin through Sane's real plugin host and use
real service keys on an in-memory SQLite database.
