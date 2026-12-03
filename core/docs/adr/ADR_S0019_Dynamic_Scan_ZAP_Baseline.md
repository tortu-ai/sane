# ADR_S0019 — Dynamic Scan: ZAP Baseline in CI

**Status:** Proposed (2026-12-03 — accepted when the pull request that adds it is merged)
**Date:** 2026-12-03
**Author:** Claude (Opus 5.5), for Doug Daulton (HPO)
**Related:**
- `.github/workflows/sec-zap.yml` — the reusable workflow this ADR gates
- `.github/workflows/core-zap.yml` — sane-core's own caller
- `.github/workflows/sec-continuous.yml`, `sec-release.yml` — the static checks (gitleaks, Semgrep, pip-audit, pnpm audit, Trivy) this complements
- `core/docs/ASVS_L1.md` — the ASVS Level 1 checklist; rows V3.2.1, V3.3.1, V3.4.1 and V14.x are the ones this scan backs up
- `ADR_S0017_HTML_Sanitizer_nh3.md` — format and S-series numbering this ADR follows

> **Numbering.** `S0018` is referenced elsewhere in the repo (`sane-dev/adr/`), so this takes `S0019`. If the registry in `sane-dev/adr/` has used that number since, renumber on merge.

---

## Context

Sane's security checks are all static today. gitleaks, Semgrep, pip-audit and pnpm audit read the code and the lockfiles (`sec-continuous.yml`); Trivy reads the images before a release (`sec-release.yml`); pytest checks the API's headers and cookies from inside the app (`tests/test_security_defaults.py`). None of them looks at what a browser actually receives from the running app, screens included.

That gap shows in the ASVS checklist. V3.2.1 is "Partly met" because the Next.js screens send no `X-Content-Type-Options`, `X-Frame-Options` or CSP of their own, and V3.3.1 because the cookies carry no `__Host-` prefix. Those findings came from reading the code by hand. A dynamic scan finds the same class of problem on every pull request, and finds it on pages nobody thought to read.

Constitution §V (Principle V, "new dependencies or stack substitutions require an ADR") applies: ZAP is a new tool in CI, pulled from outside on every run.

---

## Decision

We will run **ZAP's baseline scan** (Zed Attack Proxy, Apache-2.0; begun as an OWASP project, now maintained by its core team independently of OWASP) in CI through the official **`zaproxy/action-baseline`** GitHub Action.

**What runs.** `sec-zap.yml` is a reusable workflow (`workflow_call`), written like `tenant-isolation.yml` and `sec-release.yml` so apps built on Sane can call it too. It starts the app the way the Accessibility job already does (`core/frontend/e2e/start-backend.sh`): Postgres 16 as a service, `alembic upgrade head`, uvicorn on `:8000` with `ENV=test` and placeholder values, then `next start` on `:3000` on a production build that proxies `/api/*` to the API. ZAP then spiders the screens from `/` for a minute and passively reads every response.

**Pass or fail.** A **High**-risk alert fails the job. Medium, Low and Informational alerts are listed in the job summary and in the report artifact (HTML, Markdown and JSON) and don't fail it. The action runs with `fail_action: false`, so its exit code only means ZAP could not scan. The gate is the next step, which reads ZAP's JSON report and fails when any alert has `riskcode` 3 (High), skipping alerts ZAP itself marks as false positives (`confidence` 0). We chose parsing the report over a rules TSV of `IGNORE`/`WARN`/`FAIL` lines per rule id because the gate then reads the same as the report: it keys on ZAP's own risk rating, it needs no list of rule ids kept up to date as ZAP adds rules, and a new High rule fails without anyone adding it. The threshold is an input (`fail-riskcode`), and a rules TSV can still be passed (`rules-file`) to quiet an alert that was looked at and accepted.

**No issues, no write access.** `allow_issue_writing: false`: the action does not open or update a GitHub issue, and the job runs with `contents: read` only. The reports go to the `zap-baseline` workflow artifact.

**Pinning.**
- The action is pinned by full commit SHA: `zaproxy/action-baseline@de8ad967d3548d44ef623df22cf95c3b0baf8b25` (`v0.15.0`).
- The ZAP image is pinned by digest through the action's `docker_name` input: `ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c`, which was both `2.17.1` and `stable` on 2026-12-03. Without it the action pulls `stable`, which moves.
- Moving either is a deliberate change in a pull request, like any other pin in these workflows.

**Cost guard.** The organisation's Actions budget is $25 a month. `core-zap.yml` runs only on pull requests into `main` that touch sane-core's code (`core/**`, the uv workspace files, or the two workflow files), never on push, and not when the change is only docs (`core/docs/**`, `*.md`) or changelog fragments. A newer push to the same pull request cancels the run in progress. The job has a 25-minute timeout; a run is expected to take well under ten.

---

## What the baseline checks, and what it doesn't

**It checks** what a passive proxy can see in responses to ordinary requests:
- Security headers: CSP present and not weak, anti-clickjacking (`X-Frame-Options` or `frame-ancestors`), `X-Content-Type-Options`, HSTS on https, `Permissions-Policy`, cross-origin and cache headers. Backs ASVS **V3.2.1** and **V3.4.1**.
- Cookie flags: `HttpOnly`, `Secure` on https, `SameSite`. Backs ASVS **V3.3.1** (it does not check the `__Host-` prefix).
- Information leaks: server and framework version banners, stack traces and debug messages, private IPs, source code or hashes in responses, sensitive data in URLs. Backs parts of ASVS **V14** (data protection) and the error-handling rows.
- Mixed content, cross-domain script includes, and weak or missing anti-CSRF tokens on HTML forms (Sane's CSRF defence is the origin check plus SameSite cookies, so this rule may report forms it can't see the defence for).

**It does not:**
- Attack anything. No injection, XSS, path traversal or auth bypass attempts; that is ZAP's full (active) scan, which is slower, can change data and is out of scope here.
- Sign in. It sees the signed-out screens (`/login`, the magic-link pages) and the API routes the spider reaches through them. Pages behind sign-in are not scanned.
- Read the API as an API. The spider follows links in the screens; it does not load the OpenAPI document. The API's headers are covered by pytest (`tests/test_security_defaults.py`).
- See production's edge. In production nginx sits in front and adds headers (`deploy/docker/nginx.conf`, `nginx.https.conf`), TLS is on, and `ENV=production` turns on HSTS and `Secure` cookies. CI scans the app without nginx, over http, with `ENV=test`. So header alerts on the screens describe the app on its own, which is what an app built on Sane ships; https-only checks (HSTS, `Secure`) do not fire over http and are covered by pytest and by the deploy checks.
- Replace the static checks or human review. It is one more layer, not the gate for ASVS.

---

## Consequences

### Positive

- The first check that looks at the running app from outside, on every pull request that changes sane-core's code.
- Findings come with ZAP's rule id, URL and evidence in the job summary, and the full HTML report is one click away in the artifact.
- Apps built on Sane get the same scan by calling `sec-zap.yml` with their own folders and start command.
- No secrets, accounts or write permissions.

### Negative

- About a 1.1 GB (compressed) image pull and a few minutes of runner time per qualifying pull request, against a small budget. Mitigated by the trigger filter above.
- Medium alerts that are already known (CSP and anti-clickjacking headers on the Next.js screens, ASVS V3.2.1) will show on every run until the screens send those headers. That is the intended pressure, but it is noise until fixed.
- A passive scan has false positives. They are visible, not blocking, unless ZAP rates one High; a reviewed false positive can go in a rules file passed as `rules-file`.

### Neutral

- **Licence:** ZAP and the action are Apache-2.0, compatible with Sane's Apache-2.0. Neither ships in Sane's packages or images; they run only in CI, so `THIRD_PARTY_NOTICES` does not change.
- The threshold can be tightened to Medium (`fail-riskcode: 2`) once the known Medium alerts are fixed.

---

## Alternatives Considered

### Alternative A — Run `zap-baseline.py` with plain `docker run`

**Why rejected:** It works and needs no third-party action, but means writing and keeping up the artifact upload and report handling ourselves. The official action is a thin, readable wrapper around the same container (`docker run ... zap-baseline.py`) and is pinned by SHA, so it adds little supply-chain surface.

### Alternative B — ZAP's full scan (`action-full-scan`)

**Why rejected for now:** Active attacks take far longer, need a disposable target with seeded data, and can fail flakily on timing. Worth revisiting as a scheduled or pre-release job, not on every pull request.

### Alternative C — A rules TSV with `FAIL` on chosen rule ids

**Why rejected:** The gate would follow a hand-kept list of rule ids rather than ZAP's own risk rating, and a new High rule would not fail until someone added it. Parsing the JSON report for `riskcode` 3 says what it does in one line.

### Alternative D — Nuclei, Nikto or a commercial DAST

**Why rejected:** Nuclei and Nikto are template or signature scanners aimed at known CVEs and misconfigurations of servers, not at an app's own headers and cookies. Commercial DAST needs an account and a token, which the security workflows avoid on purpose.

---

## References

- **Internal:** `.github/workflows/sec-zap.yml`, `.github/workflows/core-zap.yml`, `core/frontend/e2e/start-backend.sh`, `core/docs/ASVS_L1.md`, `tests/test_security_defaults.py`
- **External:**
  - [ZAP Baseline Scan](https://www.zaproxy.org/docs/docker/baseline-scan/)
  - [zaproxy/action-baseline](https://github.com/zaproxy/action-baseline)
  - [ZAP passive scan rules](https://www.zaproxy.org/docs/alerts/)
  - [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/)

---

*ADR_S0019 — Proposed 2026-12-03. Immutable once Accepted; revisions require a superseding ADR.*
