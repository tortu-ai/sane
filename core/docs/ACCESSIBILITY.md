# Accessibility

WCAG 2.1 AA is the release gate for Sane's own screens. AAA is the goal.

## What is checked

`core/frontend/e2e/a11y.spec.ts` opens each core screen in Chromium with
Playwright and runs [axe-core](https://github.com/dequelabs/axe-core) on it
with the WCAG 2.0 and 2.1 level A and AA rules (axe tags `wcag2a`,
`wcag2aa`, `wcag21a`, `wcag21aa`). Any violation fails the test. Every screen
is checked twice, once in the light theme and once in the dark one (the
browser's color scheme, which the app follows by default).

| Screen | States checked |
|---|---|
| Sign in (`/login`) | sign in with password and magic link; create an account |
| Check your email (`/auth/check-email`) | after asking for a magic link |
| Verify (`/auth/verify`) | no token; a used or expired link with the "send a new link" form |
| Home (`/dashboard`) | the signed-in shell with the group switcher; a module opened in the sidebar |
| Account (`/account`) | profile and color mode |
| Settings (`/settings`) | every section, including Developer Tools (Sane admins only) and Administration |
| Admin home (`/admin`) | the list of admin pages the user may open |
| Users (`/admin/users`) | the list; sorted by email; one user opened; the delete confirmation; the print view |
| Members (`/admin/members`) | members, requests to join and open invites; the revoke confirmation |
| Audit log (`/admin/audit`) | everything; filtered to one group and an action |
| Service keys (`/admin/keys`) | group and app keys; issuing a key, with the new key shown once |
| Plugins (`/admin/plugins`) | the plugin list with its switches; a plugin waiting for a restart; the restart confirmation |

The admin tables use plain table markup with a caption, column headers with
`scope="col"`, and sortable headers as buttons inside the header cell with
`aria-sort` on the cell. Filters and paging controls have labels, the page
count is announced politely, and dialogs (confirmations, a user's groups, a
new key) are Base UI dialogs that move focus in and give it back on close.

What axe can't judge still needs a person: whether focus order makes sense,
whether text alternatives say the right thing, and anything that only shows
up while using a screen reader or the keyboard. Check those by hand when a
screen changes.

## How the run works

`pnpm test:a11y` (`e2e/playwright.config.ts`) starts two servers:

- the API, from `e2e/start-backend.sh`: a fresh Postgres database (dropped
  and made again each run; `A11Y_DATABASE_URL`, default
  `postgres:postgres@localhost:5432`) migrated to head, then uvicorn, with
  `ENV=test` and throwaway values from `e2e/env.ts`;
- the screens, with `next start` on the production build.

`e2e/global-setup.ts` then signs a user up through the ordinary password
sign-up, creates two groups, and makes the user a Sane admin with the
operator CLI (`python -m sane_core.cli admin grant`), so the admin-only
settings and pages render. It also has a second user ask to join a group,
sends one invite and issues one group key, so the admin tables have rows.
There is no test-only way in.

## Run it

From `core/frontend`, with the backend's dependencies installed
(`uv sync` in `core/backend`) and a Postgres server the suite may create
databases on (`A11Y_DATABASE_URL`, default
`postgresql+asyncpg://postgres:postgres@localhost:5432/sane_a11y_<API port>`;
the database is dropped and made again on every run):

```sh
pnpm exec playwright install chromium   # once
pnpm build
pnpm test:a11y
```

Next bakes the `/api/*` proxy target into the build, so the API listens
wherever the build points: `NEXT_PUBLIC_API_URL`, else
`http://localhost:8000`. Build and test with the same value. The screens use
port 3000, or `A11Y_WEB_PORT`.

A failure prints each rule, the elements it flagged and axe's summary of
the fix; the full axe result and a Playwright trace land in
`core/frontend/test-results/`. CI runs the same suite as the
**Accessibility** job in `.github/workflows/core.yml` and uploads that
folder when it fails.

## Exceptions

There are none. If a violation can't be fixed without a design decision,
scope the exception to one rule on one selector on that page only
(`.exclude()` or `.disableRules()` in `a11y.spec.ts`), with a comment saying
why and who owns the decision, and call it out in the pull request.

## Storybook

The Storybook a11y addon (`@storybook/addon-a11y`) shows axe results for
each story in the Storybook UI. Its test mode is `todo`, so it reports and
does not fail, and CI doesn't run the Storybook tests; this suite is the
gate.

## Colors

The design tokens in `ui/styles/tokens.css` (the `@tortu-ai/sane-ui`
package, see `ui/README.md`) are held to AA contrast for
the surfaces they are used on: light `--muted-foreground` is `oklch(0.50 0 0)`
(4.88:1 on `--surface-2`), light `--destructive` is `oklch(0.5 0.2 27.325)`
(5.56:1 as a destructive button's text on its own tint), and module and domain names that are set as
colored text use `--mod-<id>-text` and `--dom-<id>-text`, which differ from
the decorative accents where the accent is too light.
