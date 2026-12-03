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

Sanitization is :func:`sane_core.security.html.sanitize` with the
``POST_BODY`` profile, so post bodies and user HTML share one sanitizer and
one set of allowlists (``sane_core/security/html.py``). The names below are
kept for existing imports.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema

from sane_core.security.html import POST_BODY, sanitize

#: Tags a post body keeps (``POST_BODY.tags``).
ALLOWED_TAGS: frozenset[str] = POST_BODY.tags

#: Per-tag attributes a post body keeps (``POST_BODY.attributes``).
ALLOWED_ATTRIBUTES: Mapping[str, frozenset[str]] = POST_BODY.attributes

#: Every scheme a post body's links and images may use.
ALLOWED_URL_SCHEMES: frozenset[str] = POST_BODY.link_schemes | POST_BODY.image_schemes


def sanitize_html(raw: str) -> str:
    """Return post-body HTML with everything outside ``POST_BODY`` removed.

    Idempotent: sanitizing already-sanitized HTML is a no-op. For HTML a user
    typed, use :func:`sane_core.security.html.sanitize_html` (stricter).
    """
    return sanitize(raw, POST_BODY)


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
