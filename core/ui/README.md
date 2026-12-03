# @tortu-ai/sane-ui

Sane's look and shell for React / Next.js apps. Apps built on Sane install it
to look like Sane; the Sane console (`core/frontend`) uses it the same way.

- **Theme tokens:** the CSS custom properties every Sane screen reads (colors
  in light and dark, held to WCAG 2.1 AA, radii, shell dimensions, module and
  domain accents), the opt-in brand theme catalog (`data-theme` bank, ascend,
  nomad, anchor) and the Tailwind 4 `@theme` mapping.
- **Primitives:** the shadcn-style components on Base UI (Badge, Button,
  Card, Dialog, DropdownMenu, Input, Label, Select, Switch, Table, Textarea),
  `Avatar` (a user's picture, or their initials) and `cn()`.
- **Theme:** `ThemeProvider` (next-themes), `ThemeToggle` (light / dark /
  system) and `applyTokensToDocument()` for live theme previews.
- **Shell:** `ShellFrame` (Sane's six-row grid: domain ribbon, toolbar,
  subbar, work area, context bar, footer, with the sidebar beside them),
  `DomainRibbon` and `DetailDrawer`.
- **PWA shell (opt-in):** a web app manifest and a service worker on
  [Serwist](https://serwist.pages.dev) that caches build assets only and never
  an `/api` response, a page or anything sent with credentials.

Licence: Apache-2.0. Version 0.1.0 until the 1.0.0 release; it is not on npm
yet.

## Install

The package ships TypeScript sources built to `dist/` (ESM plus `.d.ts`) and
its CSS as plain files. `dist/` is not committed: the `prepare` script builds
it when pnpm installs the package.

**In this repository** it is a pnpm workspace package. `core/pnpm-workspace.yaml`
lists `frontend` and `ui`, and the console depends on it as
`"@tortu-ai/sane-ui": "workspace:*"`. `pnpm install` anywhere under `core/`
installs both and builds the package.

**In an app outside this repository** (Bugout, for example), install it from
the repository's `core/ui` folder until it is on npm. pnpm reads a sub-folder
of a git repository with `path:`; pin a commit or tag:

```bash
pnpm add "github:tortu-ai/sane#<commit>&path:/core/ui"
```

pnpm 10 runs a dependency's build script only when the project allows it, and
the package builds itself in `prepare`, so allow it in the app's
`pnpm-workspace.yaml`:

```yaml
onlyBuiltDependencies:
  - "@tortu-ai/sane-ui"
```

Installing from GitHub needs read access to the repository. Once the package
is on npm, this becomes `pnpm add @tortu-ai/sane-ui`.

Peer dependencies the app provides: `next` (15.5+), `react` and `react-dom`
(19), `next-themes` (0.4) and `tailwindcss` (4). The stylesheet also expects
`tw-animate-css` and `shadcn` (for `shadcn/tailwind.css`), as in the console.

## Use it

### Styles

In the app's `app/globals.css`:

```css
@import "tailwindcss";
@import "tw-animate-css";
@import "shadcn/tailwind.css";
@import "@tortu-ai/sane-ui/styles.css";
```

`styles.css` brings the theme catalog, the tokens, the `dark` variant, the
`@theme` mapping (so `bg-surface-1`, `text-mod-active`, `rounded-lg` and the
rest work) and the base layer, and points Tailwind at the package's compiled
components so their classes end up in the app's stylesheet. Add the app's own
rules after it. `@tortu-ai/sane-ui/tokens.css` and
`@tortu-ai/sane-ui/themes.css` are there on their own for a page that only
needs the custom properties.

The fonts come from the app: set `--font-sans` and `--font-geist-mono` on
`<html>`, for example with `next/font` (the console uses Geist and Geist Mono).

The token names are a stable contract. Override a value in the app's CSS
(`:root { --primary: ... }`) rather than renaming it.

### Theme

```tsx
// app/layout.tsx
import { ThemeProvider } from "@tortu-ai/sane-ui/theme";

<html lang="en" suppressHydrationWarning>
  <body className="bg-background text-foreground">
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      {children}
    </ThemeProvider>
  </body>
</html>
```

`<ThemeToggle />` renders the light / dark / system switch.

### Components

Import from the package root or from a narrower entry point:

```tsx
import { Button, Card, CardContent } from "@tortu-ai/sane-ui";
import { Input } from "@tortu-ai/sane-ui/ui/input";
import { cn } from "@tortu-ai/sane-ui/utils";
```

| Entry point | What |
|---|---|
| `@tortu-ai/sane-ui` | everything below except the PWA shell |
| `@tortu-ai/sane-ui/ui/<name>` | one primitive: `avatar`, `badge`, `button`, `button-variants`, `card`, `dialog`, `dropdown-menu`, `input`, `label`, `select`, `switch`, `table`, `textarea` |
| `@tortu-ai/sane-ui/utils` | `cn()` |
| `@tortu-ai/sane-ui/theme` | `ThemeProvider`, `ThemeToggle`, `applyTokensToDocument` |
| `@tortu-ai/sane-ui/shell` | `ShellFrame`, `DomainRibbon`, `DetailDrawer` |
| `@tortu-ai/sane-ui/pwa` | `withSanePwa` (next.config) |
| `@tortu-ai/sane-ui/pwa/manifest` | `saneManifest` (app/manifest.ts) |
| `@tortu-ai/sane-ui/pwa/worker` | `installSaneServiceWorker` and the caching rules (app/sw.ts) |
| `@tortu-ai/sane-ui/styles.css`, `/tokens.css`, `/themes.css` | the stylesheets |

`Avatar` shows a user's picture, or their initials on a coloured circle when
there is none or it doesn't load. The initials come from the display name,
else the email; every placeholder colour has at least 4.5:1 contrast with its
text. `alt` is required: a text such as "Profile picture of Pat Lee", or `""`
when the name is already beside it.

```tsx
import { Avatar } from "@tortu-ai/sane-ui/ui/avatar";

<Avatar src={user.picture_small_url} name={user.display_name} email={user.email}
        seed={user.id} alt="" size={32} />
```

No `transpilePackages` entry is needed: the package ships compiled
JavaScript, and its client components carry `"use client"`.

### Shell

`ShellFrame` lays out Sane's shell; the app fills the slots and says which
module and domain are active (they pick the accent colors through
`data-active-module` and `data-active-domain`):

```tsx
import { DetailDrawer, ShellFrame } from "@tortu-ai/sane-ui/shell";

<ShellFrame
  activeModule="sane"
  activeDomain="work"
  sidebar={<MySidebar />}
  toolbar={<MyToolbar />}
  subbar={<MySubbar />}
  contextBar={<MyContextBar />}
  footer={<MyFooter />}
  drawer={<DetailDrawer open={open} onClose={close}>{detail}</DetailDrawer>}
>
  {children}
</ShellFrame>
```

The console's own bars (module accordion, group switcher, user menu) stay in
`core/frontend/components/shell/` because they read core's stores and
module registry.

## The PWA shell

Off unless an app turns it on. Three files do it:

```ts
// next.config.ts
import { withSanePwa } from "@tortu-ai/sane-ui/pwa";

export default withSanePwa({ enabled: true })(nextConfig);
```

```ts
// app/sw.ts
import { installSaneServiceWorker, type SaneWorkerGlobal } from "@tortu-ai/sane-ui/pwa/worker";

declare const self: SaneWorkerGlobal;

installSaneServiceWorker({ precacheEntries: self.__SW_MANIFEST });
```

```ts
// app/manifest.ts
import { saneManifest } from "@tortu-ai/sane-ui/pwa/manifest";

export default function manifest() {
  return saneManifest({
    name: "Bugout",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
  });
}
```

Write `self.__SW_MANIFEST` out in `app/sw.ts` exactly like that: the build
replaces that text with the list of files to precache. Add `public/sw.js` to
`.gitignore`; `next build` writes it.

`withSanePwa` options: `enabled` (default `false`, the config comes back
unchanged), `swSrc` (default `app/sw.ts`), `swDest` (default
`public/sw.js`), `enableInDevelopment` (default `false`).
`installSaneServiceWorker` also takes `neverCachePrefixes`, extra path
prefixes the worker must leave alone (`["/account/"]`, say).

What the worker does:

| Request | Handling |
|---|---|
| `/api/*`, `/_next/data/*`, an app's `neverCachePrefixes` | network only, never stored |
| anything that is not a GET, or comes from another origin | network only |
| a request with an `Authorization` header | network only |
| pages (navigations) and React Server Components payloads | network only |
| hashed build output (`/_next/static/*`) | precached at install, then cache first |
| same-origin images (`/_next/image`, `.png`, `.svg`, ...) | stale while revalidate, 64 entries, 30 days |
| same-origin fonts | cache first, 16 entries, a year |
| anything else | network only |

A response is stored only if it is a 200 that is not marked `private` or
`no-store`, sets no cookie and does not vary on `Cookie` or `Authorization`.
Caches are named `sane-static`, `sane-images` and `sane-fonts`. The worker
does not reload the page when the connection comes back (that would drop form
input) and does not run under `next dev` unless `enableInDevelopment` is set.

The rules are plain functions (`classifyRequest`, `neverCacheReason`,
`isCacheableResponse` in `/pwa/worker`) and `test/pwa-*.test.ts` checks them.

In the Sane console the shell is wired but off: `SANE_PWA=1 pnpm build` in
`core/frontend` turns it on (CI builds it that way once to check it still
compiles). The console has no manifest or app icons of its own yet.

## Develop

```bash
pnpm build        # TypeScript to dist/ (ESM + .d.ts)
pnpm dev          # the same, watching; keep it running while the console's dev server is up
pnpm typecheck    # src and tests
pnpm lint
pnpm test:unit    # vitest: theme catalog hex values, Button variants, PWA caching rules
```

CI runs these in the "UI package" job of `.github/workflows/core.yml`.
New primitives go in `src/components/ui/` with relative imports that end in
`.js` (the package compiles as Node ESM).
