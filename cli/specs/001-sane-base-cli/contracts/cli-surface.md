# CLI Contract: sane-base v0.1.0

**Feature**: 001-sane-base-cli | **Date**: 2026-07-03

The command surface is a contract per ADR_S0001's breaking-change definition
(removing/renaming a CLI subcommand is MAJOR). typer implements it; rich renders all
human output. Everything here is testable from outside the process: argv in,
stdout/stderr + exit code + filesystem effects out.

## Global

```
sane-base [--version] [--help] <command> [args]
```

- `--version` → `sane-base <X.Y.Z>` on stdout, exit 0.
- Unknown command / bad usage → typer usage error, exit **2** (typer/Click default).
- All error text goes to **stderr**; reports/tables/deltas go to **stdout**.
- Color/box output degrades automatically when stdout is not a TTY (rich handles);
  `NO_COLOR` respected.
- Ambient release check (research R3): at most one line of stdout
  (`ℹ sane-core <v> is available (pinned: <v>) — run 'sane-base upgrade --check'`),
  only when inside an app, cache-fresh data exists or is fetchable within budget,
  and the command otherwise succeeded. Silent on every failure. Never affects exit
  codes.

### Exit-code map (portfolio-stable)

| Code | Meaning |
|---|---|
| 0 | success (including best-effort `--check` that couldn't reach the feed) |
| 1 | command failed: aborted scaffold, doctor FAIL, invalid manifest, verify infrastructure failure |
| 2 | usage error (unknown command/option, invalid option value) — typer-owned |
| 3 | `upgrade` verify ran and found failures (fix phase needed) |

`3` is deliberately distinct from `1` so CI/automation can tell "your app fails
against the candidate" from "the tool couldn't do its job".

---

## `sane-base init <app>`

Scaffold a new Sane app in directory `<app>` (relative to CWD, or absolute).

```
sane-base init <app> [--prefix TEXT] [--hostname TEXT]
```

| Argument/Option | Required | Semantics |
|---|---|---|
| `<app>` | yes | target directory; must not exist, or exist empty |
| `--prefix` | no | app prefix; skips the prefix prompt (non-interactive / CI) |
| `--hostname` | no | production hostname; skips the hostname prompt |

**Prompts** (exactly two at v0.1.0, ADR_S0002 §5; suppressed by the matching option):

```
App prefix (used for env vars and dev URL: <prefix>.localhost) [<app>]: 
Production hostname (e.g., <app>.example.com): 
```

- Prompt 1 default: the app directory name when it validates as a prefix, else no
  default.
- Validation (re-prompt interactively with the rule; exit 2 in non-interactive mode):
  - prefix: `^[a-z][a-z0-9]{1,19}$`
  - hostname: RFC-1123 hostname, at least two labels, no scheme/port/path
- Non-interactive mode = both options supplied, or stdin is not a TTY (then both
  options are required; missing one → exit 2 with the option named).

**Phases** (rendered as a rich progress checklist; research R5):

```
1/7 Validating inputs        4/7 Installing backend deps (uv sync)
2/7 Preflight checks         5/7 Installing frontend deps (pnpm install)
3/7 Rendering project        6/7 Configuring dev server (<prefix>.localhost)
    + git init & first commit 7/7 Verifying hello-world boot
```

Preflight requires on PATH: `git`, `uv`, `node`, `pnpm` (mkcert optional —
absence downgrades dev HTTPS to HTTP fallback with a notice, not a failure).

**Success** (exit 0): summary panel — app path, prefix, production hostname, pinned
sane-core version, dev URL, next steps (`cd <app> && ./scripts/dev.sh`,
`sane-base doctor`).

**Failure** (exit 1): rich error panel naming the failed phase, the cause, and the
retry path. Filesystem guarantee: **target directory left empty** (or absent if init
never created it); no staging residue; no orphan venvs. Specific pre-write refusals:

| Condition | Behavior |
|---|---|
| target exists, non-empty | refuse before prompting, exit 1, directory untouched |
| leftover staging sibling detected | refuse, name the residue path, instruct removal |
| required tool missing | exit 1 at preflight, tool named with install hint, nothing written |
| Ctrl-C at any phase | same cleanup guarantee as failure, exit 1 (130 acceptable per typer/Click signal handling — test asserts "non-zero and empty dir") |

**Scaffold output contract** (what must exist after success — golden-file tested):
ADR_S0002 §3 tree exactly; `backend/pyproject.toml` contains the five-field
`[tool.sane]` manifest (data-model §1); `LICENSE` = Apache 2.0 text + `NOTICE`
present; `.specify/memory/constitution.md` = Portfolio Constitution; git repo with
exactly one commit; backend health endpoint and prefix-branded frontend landing page
proven live during phase 7.

---

## `sane-base upgrade [--check]`

Must run inside a Sane app (manifest discovery per FR-005; not found → exit 1).
Neither mode ever writes to the manifest (FR-003; SC-004).

### `sane-base upgrade --check` — flag phase

```
sane-base upgrade --check
```

| Outcome | Output | Exit |
|---|---|---|
| newer release(s) exist | rich CHANGELOG delta: header `sane-core <latest> available (pinned: <pinned>)`; per newer release: version, date, Keep-a-Changelog sections; `BREAKING` entries in red-bold with ⚠, `Security` entries in bold with a SECURITY badge | 0 |
| pin is current | `✓ sane-core <pinned> is current.` | 0 |
| pin ahead of feed | notice: pin is ahead of the latest published release (dev state) — treated as current | 0 |
| feed unreachable / rate-limited / unparseable | WARN panel: what failed, why, that the flag phase is best-effort; rate-limit hint mentions `GITHUB_TOKEN` | 0 |
| manifest missing/invalid | error pointing at `sane-base doctor` | 1 |

Environment: honors `GITHUB_TOKEN` (optional). Network budget: 5s timeout, one
retry. Cache: `~/.sane/cache/releases.json`, 24h TTL, used when fetch fails.

### `sane-base upgrade` — verify phase

```
sane-base upgrade [--rebuild]
```

| Option | Semantics |
|---|---|
| `--rebuild` | discard the cached scratch venv for the candidate version and rebuild |

Behavior: resolve candidate = latest published release (must be newer than pin;
if pin is current → print "nothing to verify", exit 0). Prepare/reuse scratch venv
(`~/.sane/venvs/sane-core-<version>/`, stamp-validated per data-model §4). Run
substrate suite + app suite in an isolated workspace. Write report to
`.sane/verify-reports/<timestamp>.md` (data-model §2). Print a summary table
(suite, passed, failed) + the report path + the recommendation.

| Outcome | Report written | Exit |
|---|---|---|
| verify clean (adopt recommended) | yes (`result: clean`) | 0 |
| verify found failures (fix recommended) | yes (`result: failures`) | 3 |
| infrastructure failure (candidate unfetchable, venv unbuildable, suite couldn't execute) | **no** | 1 |
| already current | no | 0 |
| manifest missing/invalid | no | 1 |

**Never** printed, under any outcome: an instruction that sane-base has changed or
will change the pin. Adopt instructions always describe the manual edit + commit.

---

## `sane-base doctor`

```
sane-base doctor
```

Must run inside a Sane app (not found → exit 1 with "no Sane app found" guidance).

**Output**: rich table, one row per registered check (data-model §3), columns:
`Check | Status | Detail`; status cells `OK` (green) / `WARN` (yellow) / `FAIL`
(red). After the table, a "Next steps" block listing the remedy for every non-OK
row (numbered, actionable — e.g., the exact `/etc/hosts` line for a dev-server
resolution FAIL).

**Checks at v0.1.0** (fixed order): `manifest-present`, `manifest-schema`,
`manifest-contract`, `plugin-compat`, `dev-server`. All rows always render (skipped
checks show their skip reason).

| Outcome | Exit |
|---|---|
| all OK, or OK+WARN only | 0 |
| any FAIL | 1 |
| no Sane app found | 1 |

CI usage (documented in scaffold README): `sane-base doctor` as a pipeline step —
exit code is the gate (ADR_S0002 §3).

---

## Out of scope at v0.1.0 (reserved, MUST NOT exist as commands)

`sane-base dev-server`, `sane-base sync-migrations` (both v0.2.0, ADR_S0002 §4) —
invoking them today yields the standard unknown-command usage error (exit 2).
Flags reserved for v0.2.0+: `init --license <spdx-id>`, `init --ci github-actions`,
plugin selection prompts.
