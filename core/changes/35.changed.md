**Sane's migrations moved into the package**, from `core/backend/alembic/` to
`core/backend/sane_core/alembic/`, so the wheel ships them and an app that
installs sane-core from a tag can run Sane's track. Revision ids and files are
unchanged; `alembic upgrade head` in `core/backend` still works, and new
migrations go in `sane_core/alembic/versions/`.
