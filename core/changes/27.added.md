**Shared CI for apps built on Sane:** reusable workflows `ci-backend.yml`
(uv, ruff, pytest with coverage gates, optional PostgreSQL),
`ci-frontend.yml` (pnpm lint, typecheck, unit tests, build) and
`ci-licenses.yml` (fails on GPL or AGPL dependencies, LGPL allowed), which
`core.yml` now calls too. `scripts/licenses.py` runs the same licence check
locally and writes `THIRD_PARTY_NOTICES`; `pip-licenses` (MIT) is a new dev
dependency.
