**`@tortu-ai/sane-ui`** (`core/ui`, version 0.1.0, not published yet): the
package an app installs to look like Sane. It holds the theme tokens (light,
dark, the AA-fixed colors and the brand theme catalog), the shadcn-style
primitives, `ThemeProvider` / `ThemeToggle`, the shell frame (`ShellFrame`,
`DomainRibbon`, `DetailDrawer`) and an opt-in PWA shell on Serwist
(`withSanePwa`, `saneManifest`, `installSaneServiceWorker`) that caches build
assets only and never an `/api` response, a page or anything sent with
credentials. The console now imports all of these from the package; its
screens are unchanged.
