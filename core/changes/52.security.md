**Security headers on every screen.** The console sends a Content-Security-Policy
with a fresh nonce on every page (`script-src 'self' 'nonce-…' 'strict-dynamic'`,
`default-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`,
`frame-ancestors 'none'`), and `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy`, a deny-all `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`,
`Cross-Origin-Resource-Policy: same-origin` and `Cross-Origin-Embedder-Policy: credentialless`
on every route, and no longer says `X-Powered-By: Next.js`. Apps get the same from
`@tortu-ai/sane-ui/security` (`withSaneSecurityHeaders` in next.config, `saneSecurity` in
middleware.ts) and add their own hosts, such as a map tile server, with `csp.extend`. API
responses now also carry `Cross-Origin-Resource-Policy: same-site`. Every form in the screens
posts, so a sign-in form submitted before its script loads no longer puts the email in the URL.
