**Sane's tables move into a `sane` Postgres schema, and each app's tables
belong in a schema of their own.** The migration `68c07f783a8b` moves every
Sane table (rows, indexes and keys included) from `public` to `sane`, and
Sane's Alembic version table now lives at `sane.alembic_version`; an
install that kept it in `public` has it moved on the next `alembic upgrade
head`. Apps must: run Sane's track (`alembic upgrade head` in sane-core's
backend) before their own; put their tables in a schema named after the app
on a metadata from `sane_core.migrations.schema_metadata("<app>")`, with
no name prefix, and move existing prefixed tables there with a migration of
their own; make their `alembic/env.py` call
`sane_core.migrations.run_track(schema="<app>", target_metadata=...)`, so
their version table sits in their schema; point foreign keys at Sane's
column objects (`ForeignKey(User.id)`), not `"users.id"` strings; and
qualify any raw SQL against Sane's tables (`sane.users`). Index names from
the naming convention are now `ix_<table>_<column>`. Sane also refuses to
start when the installed sane-core doesn't match the app's
`[tool.sane].sane_core_version`.
