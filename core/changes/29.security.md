**XSS gate.** ESLint now fails the frontend build on `dangerouslySetInnerHTML`,
`innerHTML`/`outerHTML` assignment, `insertAdjacentHTML`, `document.write` and
`javascript:` URLs, outside the one `SafeHtml` component. Semgrep rules in
`.semgrep/xss.yml` cover the same, plus Python `HTMLResponse` built from
formatted strings, Jinja2 `autoescape=False` and `Markup()` on non-literals.
