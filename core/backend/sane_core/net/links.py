# SPDX-License-Identifier: Apache-2.0
"""Check links that people type, before Sane stores or shows them.

A link someone types (a profile website, a bookmark, an app's homepage) ends
up in an ``href`` or in a fetch, so it must be a plain web link: http or https,
a host, no user name or password in it (``https://user:pass@host`` leaks the
password and is a phishing trick), no spaces or control characters, and not
absurdly long.

Use :func:`validate_link` in code, or :data:`SafeLink` as a field type in a
request model:

.. code-block:: python

    from sane_core.net import SafeLink

    class ProfileUpdate(BaseModel):
        website: SafeLink | None = None

This only checks the link's shape. Before *fetching* a link, also run
:func:`sane_core.net.check_outbound_url`, which refuses private addresses.
"""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator

MAX_LINK_LENGTH = 2048


class InvalidLinkError(ValueError):
    """The text isn't a link Sane accepts."""


def validate_link(value: str, *, max_length: int = MAX_LINK_LENGTH) -> str:
    """Return ``value`` stripped of surrounding spaces, or raise :class:`InvalidLinkError`."""
    link = value.strip()
    if not link:
        msg = "The link is empty."
        raise InvalidLinkError(msg)
    if len(link) > max_length:
        msg = f"The link is too long (at most {max_length} characters)."
        raise InvalidLinkError(msg)
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in link):
        msg = "The link can't contain spaces or control characters."
        raise InvalidLinkError(msg)
    try:
        parts = urlsplit(link)  # ValueError on a broken [IPv6] host
        host = parts.hostname
        parts.port  # noqa: B018 — raises ValueError on a bad port
    except ValueError as exc:
        msg = "The link's host or port isn't valid."
        raise InvalidLinkError(msg) from exc
    if parts.scheme.lower() not in ("http", "https"):
        msg = "Only http and https links are allowed."
        raise InvalidLinkError(msg)
    if not host:
        msg = "The link has no host."
        raise InvalidLinkError(msg)
    if parts.username is not None or parts.password is not None:
        msg = "Links can't include a user name or password."
        raise InvalidLinkError(msg)
    return link


SafeLink = Annotated[str, AfterValidator(validate_link)]
"""A request-model field type: a link that passed :func:`validate_link` (422 if not)."""
