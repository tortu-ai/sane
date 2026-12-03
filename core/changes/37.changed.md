The JavaScript side of `core/` is one pnpm workspace (`frontend/` and `ui/`)
with its lockfile at `core/pnpm-lock.yaml`. The frontend image builds the
workspace and its standalone server now starts as `node frontend/server.js`.
