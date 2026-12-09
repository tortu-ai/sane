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
- **Security headers:** a per-request Content-Security-Policy with a nonce,
  and X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy and the
  Cross-Origin-* policies, for next.config and middleware.ts.
- **PWA shell (opt-in):** a web app manifest and a service worker on
  [Serwist](https://serwist.pages.dev) that caches build assets only and never
  an `/api` response, a page or anything sent with credentials.

Licence: Apache-2.0. Published on npm as `@tortu-ai/sane-ui`; versions stay
below 1.0.0 until the 1.0.0 release.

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
pnpm add "github:tortu-community/sane#<commit>&path:/core/ui"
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
| `@tortu-ai/sane-ui` | everything below except the PWA shell and the security headers |
| `@tortu-ai/sane-ui/ui/<name>` | one primitive: `avatar`, `badge`, `button`, `button-variants`, `card`, `dialog`, `dropdown-menu`, `input`, `label`, `select`, `switch`, `table`, `textarea` |
| `@tortu-ai/sane-ui/utils` | `cn()` |
| `@tortu-ai/sane-ui/theme` | `ThemeProvider`, `ThemeToggle`, `applyTokensToDocument` |
| `@tortu-ai/sane-ui/shell` | `ShellFrame`, `DomainRibbon`, `DetailDrawer` |
| `@tortu-ai/sane-ui/pwa` | `withSanePwa` (next.config) |
| `@tortu-ai/sane-ui/pwa/manifest` | `saneManifest` (app/manifest.ts) |
| `@tortu-ai/sane-ui/pwa/worker` | `installSaneServiceWorker` and the caching rules (app/sw.ts) |
| `@tortu-ai/sane-ui/security` | `withSaneSecurityHeaders` (next.config), `saneSecurity` (middleware.ts), `NONCE_HEADER` (app/layout.tsx) |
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

## Security headers

Every Sane screen should send a Content-Security-Policy and the usual
hardening headers. Three files do it:

```ts
// next.config.ts: no X-Powered-By; the fixed headers on every route
import { withSaneSecurityHeaders } from "@tortu-ai/sane-ui/security";
export default withSaneSecurityHeaders()(nextConfig);
```

```ts
// middleware.ts: a nonce and the CSP on every page
import { NextResponse, type NextRequest } from "next/server";
import { saneSecurity } from "@tortu-ai/sane-ui/security";

export function middleware(request: NextRequest) {
  const security = saneSecurity(request.headers, {
    csp: {
      extend: {
        // Hosts the browser loads from, beyond your own origin.
        "img-src": ["https://tiles.example.com"],
        "connect-src": ["https://tiles.example.com", "https://api.example.com"],
      },
    },
    // A feature your screens use (a "use my location" button).
    permissions: { geolocation: ["self"] },
  });
  // ...your own redirects: return security.apply(NextResponse.redirect(url));
  return security.apply(NextResponse.next({ request: { headers: security.requestHeaders } }));
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};
```

```tsx
// app/layout.tsx: next-themes' script needs the nonce too
import { headers } from "next/headers";
import { NONCE_HEADER } from "@tortu-ai/sane-ui/security";

const nonce = (await headers()).get(NONCE_HEADER) ?? undefined;
<ThemeProvider nonce={nonce} attribute="class" defaultTheme="system" enableSystem>
```

Reading `headers()` in the root layout renders every page per request, which a
nonce needs: a page built once at build time carries no nonce, and its scripts
would be blocked. Next puts the nonce on its own scripts by itself (it reads it
from the policy middleware hands it).

What you get:

| Header | Value |
|---|---|
| Content-Security-Policy | `default-src 'self'`; `script-src 'self' 'nonce-…' 'strict-dynamic'` (plus `'unsafe-eval'` under `next dev` only); `style-src 'self' 'unsafe-inline'`; `img-src 'self' data: blob:`; `font-src 'self' data:`; `connect-src 'self'`; `worker-src 'self' blob:`; `manifest-src 'self'`; `object-src 'none'`; `base-uri 'self'`; `form-action 'self'`; `frame-ancestors 'none'` |
| X-Frame-Options | `DENY` |
| X-Content-Type-Options | `nosniff` |
| Referrer-Policy | `strict-origin-when-cross-origin` |
| Permissions-Policy | camera, microphone, geolocation, payment, USB, display capture, sensors, MIDI and autoplay off; fullscreen for your own origin |
| Cross-Origin-Opener-Policy | `same-origin` |
| Cross-Origin-Resource-Policy | `same-origin` |
| Cross-Origin-Embedder-Policy | `credentialless` |

Why these choices:

- **Scripts** run only with the page's nonce, or when a script that has it
  loads them (`'strict-dynamic'`, which is how Next's chunks load). There is
  no `'unsafe-inline'` for scripts.
- **Styles** allow inline. React's `style` attributes, Next's own error pages
  and Base UI write inline styles, and a nonce can't cover a `style`
  attribute. CSS can't run script; the cost is that ZAP reports
  "CSP: style-src unsafe-inline".
- **Embedder policy** is `credentialless`, not `require-corp`: cross-origin
  images (map tiles, a Gravatar) still load, without cookies. `require-corp`
  would block every image whose server doesn't send
  Cross-Origin-Resource-Policy. Safari ignores `credentialless`.
- **Opener policy** `same-origin` breaks a sign-in that opens a popup and
  waits for it; Sane's sign-ins are full-page redirects. An app with a popup
  flow passes `coop: "same-origin-allow-popups"`.

**Zod 4** probes for eval with `Function("")` on its first object parse; it
falls back cleanly, but the browser reports a CSP violation. Turn the probe
off before your code runs, in `instrumentation-client.ts` (Next 15.3+):
`import { z } from "zod"; z.config({ jitless: true });`. The console does.

Options: `csp.extend` adds sources per directive, `csp.override` replaces a
directive, `csp.upgradeInsecureRequests` adds that directive; `permissions`
changes Permissions-Policy features; `coep` (`"credentialless"`,
`"require-corp"` or `false`), `coop`, `corp` and `frameOptions` change the
others. Pass the same header options to `withSaneSecurityHeaders()` so static
files match the pages. A source with a space, comma or semicolon in it throws.

The Sane console adds its API (`NEXT_PUBLIC_API_URL`), its map tiles
(`NEXT_PUBLIC_MAPS_TILE_URL`, else OpenStreetMap) and Gravatar to `img-src`
and `connect-src` (`core/frontend/lib/security/headers.ts`); an app with a
map does the same for its tile server.

## Develop

```bash
pnpm build        # TypeScript to dist/ (ESM + .d.ts)
pnpm dev          # the same, watching; keep it running while the console's dev server is up
pnpm typecheck    # src and tests
pnpm lint
pnpm test:unit    # vitest: theme catalog hex values, Button variants, PWA caching rules, security headers
```

CI runs these in the "UI package" job of `.github/workflows/core.yml`.
New primitives go in `src/components/ui/` with relative imports that end in
`.js` (the package compiles as Node ESM).

## Release

Set `version` in `package.json` in a PR, merge it, then tag the merge commit
`ui/vX.Y.Z` and push the tag. `.github/workflows/release-npm.yml` runs the
release security gate, type checks, lints, tests and builds the package,
checks that the version matches the tag, attaches the package to the GitHub
Release and publishes it to npm. A version with a pre-release part
(`0.2.0-rc.1`) goes out under npm's `next` tag.

Publishing uses npm's trusted publishing, so there is no token or secret.
The package's settings on npmjs.com trust the workflow `release-npm.yml` in
`tortu-community/sane`, running in the GitHub environment `npm`. A version on npm can
never be published again, even after it is removed.

npm can't create a package through trusted publishing, so the first version
was published by hand from a signed-in npm account. A new trusted-publisher
setting also has to publish once within 48 hours, or npm drops it.
