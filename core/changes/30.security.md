**Security scanning on every pull request:** `sec-continuous.yml` runs
gitleaks over the new commits, Semgrep with the community rules at a pinned
commit, pip-audit over the whole uv workspace and `pnpm audit`;
`core-security.yml` now calls it on every PR and push, not only weekly.
`sec-release.yml` adds a Trivy scan of the backend and frontend images
(failing on HIGH or CRITICAL with a fix), and `core-release.yml` runs it
before building a release. Apps built on Sane can call both. No account,
token or secret is needed.
