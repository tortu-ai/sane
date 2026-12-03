# Quickstart: Validating sane-base v0.1.0

**Feature**: 001-sane-base-cli | **Date**: 2026-07-03

Operator walkthrough — proves the three commands end-to-end. Shapes live in
[contracts/cli-surface.md](./contracts/cli-surface.md) and
[data-model.md](./data-model.md).

## Prerequisites

- Python 3.11+, `pipx`, `git`, `uv`, `node` (LTS), `pnpm` on PATH
  (`mkcert` optional — enables dev HTTPS; without it the scaffold falls back to HTTP)
- Network access to GitHub (for the pinned sane-core install and, in Scenarios 5–7,
  the Releases feed). Optional `GITHUB_TOKEN` exported to avoid rate limits.
- Install the CLI:

```bash
pipx install sane-base        # (pre-PyPI: pipx install git+https://github.com/Tortu-Sane/sane-base@v0.1.0)
sane-base --version           # expect: sane-base 0.1.0
```

## Scenario 1 — Scaffold an app (US1, SC-001)

```bash
sane-base init demoapp
# App prefix [...demoapp]: demo
# Production hostname: demo.example.com
```

Expect: seven phases complete; summary panel shows path, prefix `demo`, hostname
`demo.example.com`, pinned sane-core version, dev URL `https://demo.localhost` (or
http fallback notice); exit 0. Then verify the scaffold contract:

```bash
cd demoapp
grep -A6 '\[tool.sane\]' backend/pyproject.toml
# expect exactly: sane_core_version, app_prefix = "demo",
# production_hostname = "demo.example.com", sane_base_version = "0.1.0", scaffolded_at
head -2 LICENSE            # Apache License, Version 2.0
test -f NOTICE && echo ok
test -f .specify/memory/constitution.md && echo ok   # Portfolio Constitution installed
git log --oneline | wc -l  # expect: 1 (starter commit)
ls backend/alembic/versions/ | head   # foundational migration snapshot present
```

## Scenario 2 — Hello-world boots (US1, FR-013)

```bash
./scripts/dev.sh
# backend:  curl -s localhost:8000/api/v1/health → 200 {"status": "ok", ...}
# frontend: open https://demo.localhost — landing page acknowledges the "demo" prefix
```

(init already proved this transiently in phase 7/7; this scenario proves the
persistent dev-server pattern.)

## Scenario 3 — Atomic abort (US1, SC-002)

```bash
cd .. && rm -rf failapp
# induce a failure: disconnect network after prompts (or: chmod -w . for a
# permission failure; or Ctrl-C during phase 4/7)
sane-base init failapp --prefix fail --hostname fail.example.com
echo $?                      # non-zero
ls -A failapp 2>/dev/null    # empty (or directory absent) — no partial scaffold
ls -Ad .failapp.sane-staging-* 2>/dev/null   # nothing — no staging residue
```

Also verify the refusal paths:

```bash
mkdir busy && touch busy/keep
sane-base init busy          # refuses before prompting, exit 1, busy/keep untouched
```

## Scenario 4 — Doctor on a healthy and a broken app (US2, SC-003, SC-006)

```bash
cd demoapp && sane-base doctor
# expect: 5 rows (manifest-present, manifest-schema, manifest-contract,
#         plugin-compat, dev-server) — all OK (dev-server may WARN "HTTP fallback"
#         if mkcert absent); exit 0
```

Break it and watch it fail:

```bash
sed -i.bak '/app_prefix/d' backend/pyproject.toml
sane-base doctor; echo $?    # manifest-schema row FAIL naming app_prefix + remedy; exit 1
mv backend/pyproject.toml.bak backend/pyproject.toml
```

Outside an app:

```bash
cd /tmp && sane-base doctor; echo $?   # "no Sane app found" guidance; exit 1
```

## Scenario 5 — Flag phase (US3, SC-005)

```bash
cd demoapp
sane-base upgrade --check
# pin current  → "✓ sane-core <pinned> is current."
# newer exists → CHANGELOG delta with BREAKING red/⚠ and SECURITY badged
git diff --exit-code backend/pyproject.toml   # manifest untouched (SC-004)
```

Offline degradation:

```bash
# disconnect network (or force: HTTPS_PROXY=http://127.0.0.1:9 sane-base upgrade --check)
sane-base upgrade --check; echo $?
# WARN panel "could not reach the release feed ... best-effort"; exit 0; no mutation
```

## Scenario 6 — Verify phase (US4, SC-007)

Requires a published sane-core release newer than the app's pin (or a fixture feed in
the test environment).

```bash
sane-base upgrade
# progress: scratch venv prepare (cached at ~/.sane/venvs/sane-core-<candidate>/),
# substrate suite, app suite; summary table; report path printed
ls .sane/verify-reports/     # <timestamp>.md present
head -20 .sane/verify-reports/*.md   # front-matter: result, recommendation, suites
echo $?                      # 0 if clean, 3 if failures were found
git diff --exit-code backend/pyproject.toml   # pin unchanged in ALL cases
```

Re-run and confirm the cache:

```bash
time sane-base upgrade       # measurably faster; venv reused (no re-install)
sane-base upgrade --rebuild  # forces a fresh scratch venv
```

## Scenario 7 — Adopt loop closes (S0001 flag→verify→fix→adopt)

```bash
# after a clean verify: follow the report's adopt instructions BY HAND
$EDITOR backend/pyproject.toml   # bump [tool.sane].sane_core_version to the candidate
git commit -am "26.07.NN chore(substrate): adopt sane-core <candidate>"
sane-base upgrade --check        # "✓ sane-core <candidate> is current."
```

## Automated validation

```bash
cd sane-base
uv run ruff check && uv run ruff format --check
uv run pytest --cov=sane_base --cov-report=term-missing
# gates: suite green; ≥80% overall; 100% on sane_base/manifest.py (Constitution II)
# golden-file scaffold tests + init failure-injection matrix included in the suite
```

## Expected outcomes summary

Two questions produce a booting, doctor-clean, constitution-carrying, Apache-2.0
app; every induced failure leaves an empty directory; no command but a human ever
changes the pin — matching SC-001…SC-008.

## Results — T040 executed 2026-07-04 (Doug's Mac, macOS/arm64, Python 3.12.11)

Integration tier (`pytest -m integration`): **7/7 passed.**

- `test_full_init_reaches_hello_world` ✅ — real scaffold, `uv sync` + `pnpm install`,
  backend health 200, frontend renders the prefix; completes in <20s on warm caches.
- `test_missing_pnpm_aborts_to_empty_dir` ✅ / `test_network_failure_during_install_aborts_to_empty_dir` ✅
  / `test_readonly_parent_refused` ✅ — every induced failure left the target empty or absent (SC-002).
- `test_sigint_mid_install_leaves_empty_dir` ✅ (3.99s) — after two test-harness fixes found during
  T040: (1) installers now run in their own session with kill-tree abort semantics
  (`installer.default_runner`), (2) the test drains stdout via `communicate()` (pipe-deadlock)
  and interrupts at a deterministic point (Stage A promotion) instead of a wall-clock sleep
  that raced warm-cache installs. Ctrl-C mid-install: whole child tree killed, target rolled
  back to empty, non-zero exit — the partial-scaffold prohibition holds.
- `test_real_scratch_venv_and_suites` ✅ / `test_failing_app_suite_reports_failures` ✅ —
  verify built a real scratch venv, ran both suites, cached + reused it (SC-007).

Manual dress rehearsal (same day): `sane-base init sigapp` produced a complete, bootable,
charter-carrying app pinned to sane-core 0.4.0 in under 20 seconds.
