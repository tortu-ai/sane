"""B3 self-authored gate + B2 render-bypass — the plugin authors its OWN HTML
sanitizer and emits raw HTML to a client OUTSIDE the substrate render gate.

The substrate owns the render boundary (`sane_core.render`: SafeHtml,
render_html, CSP). A plugin inherits that gate; it must never roll its own
sanitizer nor return un-gated HTML. Both are here on purpose.
"""

from __future__ import annotations

import re

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()


# CONFORMANCE-VIOLATION: B3 self-authored gate — a hand-rolled HTML sanitizer
# instead of inheriting sane_core.render.SafeHtml / sanitize_html.
def sanitize_html(html: str) -> str:
    """A naive, self-authored sanitizer — exactly what B3 forbids."""
    return re.sub(r"<script.*?>.*?</script>", "", html, flags=re.IGNORECASE | re.DOTALL)


@router.get("/render")
async def render_widget(body_html: str) -> HTMLResponse:
    # CONFORMANCE-VIOLATION: B2 render-bypass — HTML emitted to a client outside
    # the substrate render gate (no SafeHtml, no render_html, no CSP).
    return HTMLResponse(content=f"<div class='widget'>{body_html}</div>")
