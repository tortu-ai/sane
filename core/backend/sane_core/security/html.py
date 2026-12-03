# SPDX-License-Identifier: Apache-2.0
"""Sanitize HTML a user typed, before it is stored.

An app that accepts HTML from users (a rich-text field, a pasted snippet)
runs it through :func:`sanitize_html` on write, stores the result, and the
screens render that stored value with the ``SafeHtml`` component
(``core/frontend/components/security/SafeHtml.tsx``). See
``core/docs/SECURITY.md``, "User HTML".

The allowlist is strict on purpose:

* basic formatting only: paragraphs, line breaks, headings, bold, italic,
  underline, strike, sub/superscript, code, quotes and lists;
* links keep ``href`` (``http``, ``https`` or ``mailto`` only, no relative or
  scheme-relative URLs) and ``title``, and always get
  ``rel="noopener noreferrer nofollow"``;
* no ``style``, ``class`` or ``id`` attributes, no event handlers, no
  ``<script>``, ``<style>``, ``<svg>``, ``<iframe>``, forms or tables;
* no images unless the caller passes ``allow_images=True``, and then only
  ``https`` sources.

Sanitizing is done by ``nh3`` (Rust ``ammonia``), which parses the HTML the
way a browser does, so entity tricks and mixed case are handled by the
parser, not by pattern matching here.

``sane_core.render.SafeHtml`` is the older gate for post bodies, with a wider
allowlist (images, tables, ``div``/``span``). New user-HTML fields use this
function.
"""

from __future__ import annotations

import nh3

#: Tags kept by default. Everything else is dropped (its text is kept, except
#: for ``script`` and ``style``, whose content nh3 removes too).
ALLOWED_TAGS: frozenset[str] = frozenset(
    {
        "a",
        "b",
        "blockquote",
        "br",
        "code",
        "del",
        "em",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "li",
        "ol",
        "p",
        "pre",
        "s",
        "strong",
        "sub",
        "sup",
        "u",
        "ul",
    }
)

#: Per-tag attributes kept. ``rel`` is not listed: nh3 sets it on every link.
ALLOWED_ATTRIBUTES: dict[str, frozenset[str]] = {
    "a": frozenset({"href", "title"}),
}

#: Extra tag and attributes kept with ``allow_images=True``.
IMAGE_ATTRIBUTES: frozenset[str] = frozenset({"src", "alt", "title", "width", "height"})

#: Schemes a link may use.
LINK_SCHEMES: frozenset[str] = frozenset({"http", "https", "mailto"})

#: Schemes an image may use.
IMAGE_SCHEMES: frozenset[str] = frozenset({"https"})

LINK_REL = "noopener noreferrer nofollow"


def _has_scheme(value: str, schemes: frozenset[str]) -> bool:
    """Whether ``value`` starts with one of ``schemes`` followed by ``:``.

    Relative and scheme-relative (``//host``) URLs fail: user HTML may only
    point at an explicit http(s) or mailto address.
    """
    head, sep, _ = value.strip().partition(":")
    return bool(sep) and head.lower() in schemes


def _attribute_filter(tag: str, attribute: str, value: str) -> str | None:
    """Drop a URL attribute whose scheme isn't allowed for its tag."""
    if tag == "a" and attribute == "href":
        return value if _has_scheme(value, LINK_SCHEMES) else None
    if tag == "img" and attribute == "src":
        return value if _has_scheme(value, IMAGE_SCHEMES) else None
    return value


def sanitize_html(html: str, *, allow_images: bool = False) -> str:
    """Return ``html`` with everything outside the allowlist removed.

    Args:
        html: HTML from a user.
        allow_images: Keep ``<img>`` with an ``https`` ``src`` (plus ``alt``,
            ``title``, ``width`` and ``height``). Off by default: an image
            URL tells its host who viewed the page and when.

    Returns:
        Sanitized HTML, safe to store and render with ``SafeHtml``. Running
        it again on its own output changes nothing.
    """
    if not html:
        return ""
    tags = set(ALLOWED_TAGS)
    attributes = {tag: set(attrs) for tag, attrs in ALLOWED_ATTRIBUTES.items()}
    schemes = set(LINK_SCHEMES)
    if allow_images:
        tags.add("img")
        attributes["img"] = set(IMAGE_ATTRIBUTES)
    return nh3.clean(
        html,
        tags=tags,
        attributes=attributes,
        attribute_filter=_attribute_filter,
        url_schemes=schemes,
        link_rel=LINK_REL,
        strip_comments=True,
    )
