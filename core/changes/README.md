# Changelog fragments

Don't edit `core/CHANGELOG.md` in a pull request. Add a small file here
instead. Every PR used to add lines at the top of the same section, so each
merge left the other open PRs with a conflict. Fragments are separate files,
so they never conflict. [towncrier](https://towncrier.readthedocs.io/) (MIT)
writes them into the changelog when a release is cut.

## Name

`<PR number>.<type>.md`, for example `42.added.md`.

- **Types:** `breaking`, `security`, `added`, `changed`, `deprecated`,
  `removed`, `fixed`. They become the `### BREAKING`, `### Security`,
  `### Added` … headings, in that order.
- **More than one entry of a type in one PR:** add a counter,
  `42.added.1.md`, `42.added.2.md`.
- **No PR number yet:** start the name with `+`, as in `+maps-plugin.added.md`.
  Rename it to the number once the PR exists, so the entry links to it.

## Content

One changelog bullet, written as plain Markdown with no leading `- ` and no
indentation. towncrier adds the bullet and the link to the PR.

```markdown
**Groups API** at `/api/v1/groups`: create a group, invite people by email,
accept an invite and manage members and roles.
```

Preview what the next release would say:

```sh
uvx towncrier@24.8.0 build --draft --version next
```
