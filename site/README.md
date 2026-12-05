# sane.build

The public page for Sane: what it is, with links to the code and the live
demo. One static HTML page and a stylesheet; no build step, no scripts, no
outside requests (fonts are the visitor's own system fonts).

| file | what it is |
|------|------------|
| `public/` | the site: `index.html`, `styles.css`, `404.html`, logo images |
| `nginx.conf` | static nginx config, with the same security headers as Traefik |
| `compose.yml` | how Blackbird serves it: nginx behind Traefik at `sane.build` |

## Look at it locally

```bash
cd site/public && python3 -m http.server 8000   # then open http://localhost:8000
```

## Accessibility

WCAG 2.1 AA is the gate and AAA the goal. Every text colour pair in
`styles.css` clears 7:1 in both light and dark (AAA), focus rings are
visible, there's a skip link, and motion respects `prefers-reduced-motion`.

## Deploy

Deploys go through an ops pull request in `tortu-internal/ops-digitalocean`,
which Doug merges and Blackbird runs. That PR copies this folder to
`/srv/sites/sane.build/site/` on the droplet and runs
`docker compose -p sanesite up -d` there, then checks
`curl -fsS https://sane.build/health`.

DNS (Cloudflare, DNS only, grey cloud): an `A` record for `sane.build`
pointing at the droplet's reserved IP. Traefik needs it in place before
the first start, or it can't get the certificate.

The demo link points at `demo.sane.build`. Change it in `public/index.html`
(two places) if the demo moves.
