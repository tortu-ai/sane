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

4. Bump `version` in `core/backend/pyproject.toml`, open the PR, and merge it.

5. Tag the merge commit `core/vX.Y.Z` and push the tag. `core-release.yml`
   builds the wheel and publishes the GitHub Release.
