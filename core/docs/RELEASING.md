# Releasing sane-core

Changelog entries live as fragments in `core/changes/` until a release
(see [`../changes/README.md`](../changes/README.md)). Cutting a release turns
them into a section of `core/CHANGELOG.md`.

1. On a branch off `main`, preview the notes:

   ```sh
   uvx towncrier@24.8.0 build --draft --version X.Y.Z
   ```

2. Write them. This adds `## [X.Y.Z] — <today>` under the
   `<!-- towncrier release notes start -->` marker and `git rm`s the fragments:

   ```sh
   uvx towncrier@24.8.0 build --yes --version X.Y.Z
   ```

3. **First release with fragments only:** the hand-written `## [Unreleased]`
   section from before fragments sits just below the new section. Move its
   entries into the matching headings of `## [X.Y.Z]` and delete the
   `## [Unreleased]` heading. Later releases skip this step.

4. Bump `version` in `core/backend/pyproject.toml`, and refresh the
   third-party notices (on Linux x64, as CI and the Docker images are, since
   some packages are per platform; run `pnpm install --frozen-lockfile` in
   `core/frontend` first):

   ```sh
   python3 scripts/licenses.py notices
   ```

   CI warns when `THIRD_PARTY_NOTICES` is out of date. Open the PR and merge
   it.

5. Tag the merge commit `core/vX.Y.Z` and push the tag. `release.yml` first
   runs the release security gate (`sec-release.yml`: gitleaks over the whole
   history, Semgrep, pip-audit, pnpm audit, and Trivy on both Docker images,
   failing on HIGH or CRITICAL vulnerabilities that have a fix), then builds
   the wheel and sdist, checks their version matches the tag, attaches them to
   the GitHub Release and uploads them to PyPI. If Trivy fails on a
   base-image package, rebuild on a newer base image or upgrade the package
   in the Dockerfile, and tag again.

## PyPI

Publishing uses PyPI's trusted publishing, so there is no token or secret.
On PyPI, each project (`sane-core`, `sane-cli`) trusts the workflow
`release.yml` in `tortu-community/sane`, running in the GitHub environment `pypi`.
Renaming either stops publishing until the PyPI settings match.

A version on PyPI can never be uploaded again, even after it is deleted, so
the build checks that the package's version matches the tag first. To publish
a tag that was pushed before `release.yml` existed, run the workflow by hand
from `main` (Actions, release, Run workflow) with that tag.

## Releasing sane-cli

The CLI keeps its own hand-written `cli/CHANGELOG.md`. Set `__version__` in
`cli/sane_cli/__init__.py` and add the changelog section in a PR, merge it,
then tag the merge commit `cli/vX.Y.Z`. The same `release.yml` runs the
security gate (without the image scans), builds the CLI and publishes it to
the GitHub Release and PyPI.
