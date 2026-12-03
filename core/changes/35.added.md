**Run Sane's migrations from the installed package:** `python -m sane_core.cli db upgrade`
brings Sane's track to head, then the app's own track (its `alembic.ini`,
given with `--app-config` or found in the current folder).
`sane_core.migrations.upgrade_database(app_config)` does the same from a
deploy script, and `sane_config()` is an Alembic config for Sane's track
alone. See `docs/DATA_MODEL.md`, "Schemas and migration tracks".
