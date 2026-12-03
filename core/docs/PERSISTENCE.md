# Sane Persistence Contract

> **Update (Dec 2026): Sane runs only on Postgres.** sane-core refuses a
> SQLite `DATABASE_URL`, and its own dev compose now runs a Postgres container
> on the named volume `sane_dev_postgres`. The SQLite dev-tier canon below, and
> the `sane doctor` / scaffold code that follows it, are still to be updated.

> **Status: Normative.** Every Sane app MUST persist its state to a durable,
> container-external location. This contract is enforced (WARN-tier) by
> `sane doctor`'s `persistence-durable` check, emitted by the `sane-cli`
> scaffolder, and preserved by the sane boot migration path.

## The rule

**App state MUST persist to a durable, container-external location.** Storing
state inside the container's writable layer is **non-conformant**: it is
destroyed on every rebuild, redeploy, or `docker compose down`. "State" means
the app's database and any operator/user data the app is the system of record
for.

Non-conformant (ephemeral, in-container):

```
DATABASE_URL=sqlite+aiosqlite:///./app.db      # relative → inside the container
```

Conformant (durable, on a named volume at an absolute mount):

```
DATABASE_URL=sqlite+aiosqlite:////data/app.db  # absolute → the /data named volume
```

## Dev-tier canonical: SQLite on a named volume

For the dev tier the canonical durable store is **SQLite on a mounted named
volume**, with `DATABASE_URL` pointing at an **absolute** path under that mount:

- A **named volume** (not a bind mount, not the container's writable layer) holds the data.
- The volume is mounted at an **absolute** in-container path — the standard is `/data`.
- `DATABASE_URL` uses the **four-slash** absolute SQLite form (`sqlite+aiosqlite:////data/<app>.db`) so the file lands on the volume.
- The volume follows the naming convention `<app_prefix>_db`.

### Reference implementation — sane-core's own `docker-compose.yml`

sane-core is already conformant and is the reference. Its dev compose declares a
named volume, mounts it at `/data`, and sets an absolute `DATABASE_URL`:

```yaml
services:
  backend:
    environment:
      DATABASE_URL: sqlite+aiosqlite:////data/sane.db   # absolute, on the volume
    volumes:
      - sane_dev_db:/data                                # named volume at /data

volumes:
  sane_dev_db:
    name: sane_dev_db
```

Any Sane app's dev compose should mirror this shape
(`<app_prefix>_db:/data` + `sqlite+aiosqlite:////data/<app_prefix>.db`).

## Declaring persistence — the `[tool.sane.persistence]` descriptor

Every app declares its persistence posture in its `[tool.sane]` manifest
(`backend/pyproject.toml`):

```toml
[tool.sane.persistence]
mode = "durable-volume"   # durable-volume | managed-db | ephemeral
mount = "/data"           # absolute in-container mount of the named volume
url_env = "DATABASE_URL"  # env var carrying the database URL
```

- `mode`
  - **`durable-volume`** — dev-tier canonical: SQLite on a named volume mounted at `mount`, with an absolute `DATABASE_URL`. Conformant.
  - **`managed-db`** (future) — state lives in an external managed database (e.g. Postgres); `url_env` resolves to a non-file URL. Conformant.
  - **`ephemeral`** — explicit, non-conformant opt-out. In-container storage. A durability WARN is expected and intended for this mode.
- `mount` — the absolute in-container mount of the named volume.
- `url_env` — the environment variable that carries the database URL.

Volume-name convention: `<app_prefix>_db`. The descriptor is the single source
of truth read by `sane doctor`, the scaffold/migrate emitters, and
`mcp-deploy deploy_dev`.

## Conformance (doctor)

`sane doctor`'s `persistence-durable` check is **WARN-only** (never FAIL).
It reads the descriptor + the dev compose and:

- **WARNs** when the resolved `DATABASE_URL` is a relative SQLite path (`sqlite…:///./`), OR the compose has no named-volume mount at the declared `mount`, OR `mode = "ephemeral"`, OR the descriptor is absent.
- **OK** when the URL is absolute under the declared `mount` on a named volume (`durable-volume`), or `mode = "managed-db"` with a non-file URL.

The hard, fail-closed gate lives at the **deploy tier** (`mcp-deploy deploy_dev`),
not at dev/build time — a developer iterating locally is never hard-blocked.

## Roadmap

`durable-volume` is the dev-tier baseline today. `managed-db` extends the same
descriptor to external managed databases for higher tiers; a future
`media_mount` / second-store key extends it to durable media/blob storage
(`media_store_dir` — the named fast-follow) with no rework. The contract and the
doctor oracle already accept the shape.
