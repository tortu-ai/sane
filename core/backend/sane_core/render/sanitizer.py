"""HTML sanitizer + the ``SafeHtml`` gate type.

This is the *structural* half of the render gate for authored HTML (audit
F1 — ``body_html`` stored-XSS landmine). The design principle is that a
``SafeHtml`` value *cannot exist* unless its content has already passed the
sanitizer:

* ``SafeHtml.__new__`` runs the sanitizer unconditionally, so **every**
  construction path — ``SafeHtml(raw)``, Pydantic validation, a copy — yields
  sanitized bytes. There is no constructor that stores a raw string.
* Pydantic treats ``SafeHtml`` as a validated string type: any model field
  typed ``SafeHtml`` re-runs the sanitizer on every ``model_validate`` /
  ``__init__``. A route returning such a model therefore emits sanitized HTML
  whether or not the author remembered to sanitize.

Sanitization is delegated to ``nh3`` (Rust ``ammonia`` bindings) — a vetted
allowlist sanitizer. We never hand-roll regex stripping.
"""

from __future__ import annotations

from typing import Any

import nh3
from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema

# ---------------------------------------------------------------------------
# Allowlist — formatting/structure tags only. No <script>, <style>, <iframe>,
# <object>, <embed>, <form>, event-handler attributes, or non-http(s) URLs.
# ---------------------------------------------------------------------------

ALLOWED_TAGS: frozenset[str] = frozenset(
    {
        "a",
        "abbr",
        "b",
        "blockquote",
        "br",
        "code",
        "del",
        "div",
        "em",
        "figcaption",
        "figure",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "img",
        "li",
        "mark",
        "ol",
        "p",
        "pre",
        "s",
        "small",
        "span",
        "strong",
        "sub",
        "sup",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "u",
        "ul",
    }
)

# Per-tag attribute allowlist. Everything not listed is dropped — including
# every ``on*`` event handler and ``style`` (blocks inline-CSS injection).
ALLOWED_ATTRIBUTES: dict[str, set[str]] = {
    # NB: no "rel" here — nh3 manages the rel attribute itself because
    # ``link_rel`` is set below (listing it too is a hard nh3 error).
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
}

# Only these URL schemes survive on href/src. Kills javascript:, data:,
# vbscript:, file:, etc. (audit F2 is the frontend twin of this rule).
ALLOWED_URL_SCHEMES: frozenset[str] = frozenset({"http", "https", "mailto"})

# rel forced onto every surviving <a> so sanitized links can't reach back
# into the opener context.
_LINK_REL = "noopener noreferrer nofollow"


def sanitize_html(raw: str) -> str:
    """Return ``raw`` with everything outside the allowlist removed.

    Idempotent: sanitizing already-sanitized HTML is a no-op. Delegates to
    ``nh3.clean`` (ammonia) — a vetted allowlist sanitizer, not regex.
    """
    if not raw:
        return ""
    return nh3.clean(
        raw,
        tags=set(ALLOWED_TAGS),
        attributes={tag: set(attrs) for tag, attrs in ALLOWED_ATTRIBUTES.items()},
        url_schemes=set(ALLOWED_URL_SCHEMES),
        link_rel=_LINK_REL,
        strip_comments=True,
    )


class SafeHtml(str):
    """A ``str`` subclass whose value is *always* sanitized HTML.

    Constructing a ``SafeHtml`` sanitizes its input. Because the guarantee
    lives in ``__new__``, there is no way to obtain a ``SafeHtml`` instance
    that wraps un-sanitized markup short of bypassing object construction
    entirely (e.g. Pydantic's explicitly-unsafe ``model_construct``, which
    skips validation and would leave a *plain* ``str`` in the field — see the
    render-gate test that forbids that path).
    """

    __slots__ = ()

    def __new__(cls, value: str = "") -> SafeHtml:
        return super().__new__(cls, sanitize_html(str(value)))

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        # Validate from a str, then coerce through SafeHtml.__new__ (which
        # sanitizes). Serializes as the (already sanitized) plain string.
        return core_schema.no_info_after_validator_function(
            cls,
            core_schema.str_schema(),
            serialization=core_schema.plain_serializer_function_ser_schema(str),
        )
