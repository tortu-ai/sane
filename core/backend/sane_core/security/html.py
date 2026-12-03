# SPDX-License-Identifier: Apache-2.0
"""Sane's one HTML sanitizer, and the one place its allowlists are defined.

Every piece of HTML that came from a person is cleaned here before it is
stored or sent. There are two profiles, both run by :func:`sanitize`:

* :data:`USER_HTML`, used by :func:`sanitize_html`, for HTML a user typed
  (a rich-text field, a pasted snippet). An app runs it on write, stores the
  result, and the screens render that stored value with the ``SafeHtml``
  component (``core/frontend/components/security/SafeHtml.tsx``). See
  ``core/docs/SECURITY.md``, "User HTML".
* :data:`POST_BODY`, used by ``sane_core.render.SafeHtml`` and
  ``sane_core.render.sanitize_html``, for post bodies
  (``/api/v1/sane/content``). It is :data:`USER_HTML` plus images, tables,
  figures and ``div``/``span``/``mark``/``small``/``abbr``, and it keeps
  relative links.

:data:`USER_HTML` is strict on purpose:

* basic formatting only: paragraphs, line breaks, headings, bold, italic,
  underline, strike, sub/superscript, code, quotes and lists;
* links keep ``href`` (``http``, ``https`` or ``mailto`` only, no relative or
  scheme-relative URLs) and ``title``, and always get
  ``rel="noopener noreferrer nofollow"``;
* no ``style``, ``class`` or ``id`` attributes, no event handlers, no
  ``<script>``, ``<style>``, ``<svg>``, ``<iframe>``, forms or tables;
* no images unless the caller passes ``allow_images=True``
  (:data:`USER_HTML_WITH_IMAGES`), and then only ``https`` sources.

In both profiles ``title`` and ``lang`` are kept on every allowed tag (nh3
keeps them by default and has no switch for it), comments are dropped, and a
URL that starts with two slashes or backslashes (``//host``, ``/\\host``),
which a browser follows to another site, is dropped.

Sanitizing is done by ``nh3`` (Rust ``ammonia``), which parses the HTML the
way a browser does, so entity tricks and mixed case are handled by the
parser, not by pattern matching here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType

import nh3

#: Tags kept by :data:`USER_HTML`. Everything else is dropped (its text is
#: kept, except for ``script`` and ``style``, whose content nh3 removes too).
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

#: Tags :data:`POST_BODY` keeps on top of :data:`ALLOWED_TAGS`.
POST_BODY_EXTRA_TAGS: frozenset[str] = frozenset(
    {
        "abbr",
        "div",
        "figcaption",
        "figure",
        "img",
        "mark",
        "small",
        "span",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
    }
)

#: Attributes a link keeps. ``rel`` is not listed: nh3 sets it on every link.
LINK_ATTRIBUTES: frozenset[str] = frozenset({"href", "title"})

#: Attributes an image keeps, where a profile allows images.
IMAGE_ATTRIBUTES: frozenset[str] = frozenset({"src", "alt", "title", "width", "height"})

#: Per-tag attributes :data:`USER_HTML` keeps.
ALLOWED_ATTRIBUTES: Mapping[str, frozenset[str]] = MappingProxyType({"a": LINK_ATTRIBUTES})

#: Per-tag attributes :data:`POST_BODY` keeps.
POST_BODY_ATTRIBUTES: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "a": LINK_ATTRIBUTES,
        "img": IMAGE_ATTRIBUTES,
        "td": frozenset({"colspan", "rowspan"}),
        "th": frozenset({"colspan", "rowspan", "scope"}),
    }
)

#: Schemes a link may use, in every profile.
LINK_SCHEMES: frozenset[str] = frozenset({"http", "https", "mailto"})

#: Schemes a :data:`USER_HTML_WITH_IMAGES` image may use.
IMAGE_SCHEMES: frozenset[str] = frozenset({"https"})

#: Schemes a :data:`POST_BODY` image may use. Wider than :data:`IMAGE_SCHEMES`
#: because post bodies always allowed these; ``mailto`` is kept only so stored
#: posts read back unchanged (such an image doesn't load).
POST_BODY_IMAGE_SCHEMES: frozenset[str] = frozenset({"http", "https", "mailto"})

#: ``rel`` set on every link, so a linked page can't reach back into ours.
LINK_REL = "noopener noreferrer nofollow"

# An RFC 3986 scheme: a letter, then letters, digits, "+", "-" or ".".
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*")

# Characters a browser strips from both ends of a URL (C0 controls and space)
# and removes from anywhere inside it (tab, line feed, carriage return).
_URL_EDGE = "".join(chr(code) for code in range(0x21))
_URL_INSIDE = str.maketrans("", "", "\t\n\r")


@dataclass(frozen=True)
class HtmlProfile:
    """What one kind of HTML may keep.

    Attributes:
        name: Short name, for errors and tests.
        tags: Tags kept; everything else is dropped.
        attributes: Per-tag attributes kept (``title`` and ``lang`` are kept
            on every tag by nh3). Never list ``rel``: nh3 sets it on links.
        link_schemes: Schemes an ``<a href>`` may use.
        image_schemes: Schemes an ``<img src>`` may use.
        relative_urls: Keep relative URLs (``/path``, ``page``, ``?q``,
            ``#id``) in ``href`` and ``src``. A URL starting with two slashes
            or backslashes is dropped either way.
    """

    name: str
    tags: frozenset[str]
    attributes: Mapping[str, frozenset[str]]
    link_schemes: frozenset[str]
    image_schemes: frozenset[str] = frozenset()
    relative_urls: bool = False

    def __post_init__(self) -> None:
        stray = set(self.attributes) - self.tags
        if stray:
            raise ValueError(f"{self.name}: attributes listed for tags it drops: {sorted(stray)}")
        if "rel" in self.attributes.get("a", frozenset()):
            raise ValueError(f"{self.name}: don't list rel on <a>; nh3 sets it on every link")
        if "img" in self.tags and not self.image_schemes:
            raise ValueError(f"{self.name}: keeps <img> but allows no image scheme")


#: HTML a user typed: basic formatting and links, no images.
USER_HTML = HtmlProfile(
    name="user_html",
    tags=ALLOWED_TAGS,
    attributes=ALLOWED_ATTRIBUTES,
    link_schemes=LINK_SCHEMES,
)

#: :data:`USER_HTML` plus ``<img>`` with an ``https`` source.
USER_HTML_WITH_IMAGES = HtmlProfile(
    name="user_html_with_images",
    tags=ALLOWED_TAGS | {"img"},
    attributes=MappingProxyType({**ALLOWED_ATTRIBUTES, "img": IMAGE_ATTRIBUTES}),
    link_schemes=LINK_SCHEMES,
    image_schemes=IMAGE_SCHEMES,
)

#: Post bodies: :data:`USER_HTML` plus images, tables, figures,
#: ``div``/``span``/``mark``/``small``/``abbr`` and relative links.
POST_BODY = HtmlProfile(
    name="post_body",
    tags=ALLOWED_TAGS | POST_BODY_EXTRA_TAGS,
    attributes=POST_BODY_ATTRIBUTES,
    link_schemes=LINK_SCHEMES,
    image_schemes=POST_BODY_IMAGE_SCHEMES,
    relative_urls=True,
)


def _leaves_the_site(url: str) -> bool:
    """Whether ``url`` starts with two slashes or backslashes, in any mix.

    A browser reads ``//host``, ``/\\host`` and ``\\\\host`` (after removing
    tabs and line breaks) as a link to another host on the page's scheme, so
    such a URL looks relative but isn't.
    """
    head = url.translate(_URL_INSIDE).strip(_URL_EDGE)[:2]
    return len(head) == 2 and all(char in "/\\" for char in head)


def url_allowed(url: str, schemes: frozenset[str], *, relative: bool) -> bool:
    """Whether a profile keeps ``url`` in an ``href`` or ``src``.

    Args:
        url: The attribute's value, entities already decoded by the parser.
        schemes: Schemes allowed for this attribute (lower case).
        relative: Keep a URL with no scheme.

    Returns:
        False for a URL that leaves the site while looking relative; for one
        with a scheme, whether that scheme is in ``schemes``; otherwise
        ``relative``. nh3 checks the scheme again on what is kept.
    """
    if _leaves_the_site(url):
        return False
    head, sep, _ = url.strip().partition(":")
    if sep and _SCHEME.fullmatch(head):
        return head.lower() in schemes
    return relative


def _attribute_filter(profile: HtmlProfile, tag: str, attribute: str, value: str) -> str | None:
    """Drop an ``href`` or ``src`` the profile doesn't allow; keep the rest."""
    if tag == "a" and attribute == "href":
        allowed = url_allowed(value, profile.link_schemes, relative=profile.relative_urls)
        return value if allowed else None
    if tag == "img" and attribute == "src":
        allowed = url_allowed(value, profile.image_schemes, relative=profile.relative_urls)
        return value if allowed else None
    return value


def sanitize(html: str, profile: HtmlProfile) -> str:
    """Return ``html`` with everything outside ``profile`` removed.

    Args:
        html: HTML from a person.
        profile: What the HTML may keep, e.g. :data:`USER_HTML` or
            :data:`POST_BODY`.

    Returns:
        Sanitized HTML. Running it again on its own output changes nothing.
    """
    if not html:
        return ""
    return nh3.clean(
        html,
        tags=set(profile.tags),
        attributes={tag: set(attrs) for tag, attrs in profile.attributes.items()},
        attribute_filter=partial(_attribute_filter, profile),
        url_schemes=set(profile.link_schemes | profile.image_schemes),
        link_rel=LINK_REL,
        strip_comments=True,
    )


def sanitize_html(html: str, *, allow_images: bool = False) -> str:
    """Sanitize HTML a user typed with the :data:`USER_HTML` profile.

    Args:
        html: HTML from a user.
        allow_images: Keep ``<img>`` with an ``https`` ``src`` (plus ``alt``,
            ``title``, ``width`` and ``height``). Off by default: an image
            URL tells its host who viewed the page and when.

    Returns:
        Sanitized HTML, safe to store and render with ``SafeHtml``. Running
        it again on its own output changes nothing.
    """
    return sanitize(html, USER_HTML_WITH_IMAGES if allow_images else USER_HTML)
