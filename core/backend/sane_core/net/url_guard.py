# SPDX-License-Identifier: Apache-2.0
"""Refuse outbound fetches to private, loopback and link-local addresses.

Anything that fetches a URL a user typed (app registration, health polling)
must not become a proxy into the host's own network: cloud metadata
(169.254.169.254), localhost admin ports, or the private LAN. Callers run
:func:`check_outbound_url` right before each request and never follow
redirects, so a public host can't bounce the request somewhere internal.

The check resolves the hostname and requires every address to be globally
routable. A hostname whose DNS answer changes between this check and the
request (DNS rebinding) is not covered; the redirect ban and the
no-response-body rule keep what such a request can return to almost nothing.

``REGISTRY_ALLOW_PRIVATE_URLS=true`` turns the address check off for local
development, where apps really do live on localhost.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

from sane_core.config import get_settings


class UnsafeURLError(ValueError):
    """The URL is not one Sane will fetch on a user's behalf."""


def _is_public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def check_outbound_url(url: str) -> None:
    """Raise :class:`UnsafeURLError` unless ``url`` is safe to fetch.

    Requires http(s), a host, no credentials in the URL, and (unless private
    URLs are allowed in settings) that every address the host resolves to is
    public.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        msg = "Only http and https URLs can be fetched."
        raise UnsafeURLError(msg)
    host = parts.hostname
    if not host:
        msg = "The URL has no host."
        raise UnsafeURLError(msg)
    if parts.username or parts.password:
        msg = "URLs with credentials can't be fetched."
        raise UnsafeURLError(msg)
    if get_settings().registry_allow_private_urls:
        return

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        addrs = [str(literal)]
    else:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                host,
                parts.port or (443 if parts.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            msg = "The host could not be resolved."
            raise UnsafeURLError(msg) from exc
        addrs = [str(info[4][0]) for info in infos]
    if not addrs or not all(_is_public(a) for a in addrs):
        msg = "The URL points at a private, loopback or link-local address."
        raise UnsafeURLError(msg)
