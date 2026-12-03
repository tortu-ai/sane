**Alembic tracks for apps and plugins** in `sane_core.migrations`:
`schema_metadata(schema)` gives an app or plugin a metadata in its own
schema, and `run_track(schema=..., target_metadata=...)` runs its
`alembic/env.py` as its own track, with its version table in that schema
and autogenerate and `alembic check` kept to it. **Version check at
startup:** `create_sane_app` reads the app's `[tool.sane].sane_core_version`
(an exact release, or a specifier such as `">=1.0,<2"`) and stops with a
`SaneVersionError` naming both versions when the installed sane-core
doesn't match. See `docs/DATA_MODEL.md`, "Schemas and migration tracks".
