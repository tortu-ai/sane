**One HTML sanitizer.** Post bodies (`sane_core.render.SafeHtml` and
`sane_core.render.sanitize_html`) and user HTML (`sane_core.security.html.sanitize_html`)
now run the same nh3 sanitizer, `sane_core.security.html.sanitize`, with named profiles
(`POST_BODY`, `USER_HTML`) defined in one module. Existing imports keep working, and
user HTML is cleaned exactly as before. Post bodies are cleaned as before except that a
link or image URL starting with two slashes or backslashes (`//host`, `/\host`,
`\\host`), which a browser follows to another site although it reads as relative, is
now dropped.
