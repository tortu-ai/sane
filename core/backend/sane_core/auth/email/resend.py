# SPDX-License-Identifier: Apache-2.0
"""Resend implementation of the magic-link sender.

Per research.md R4, this is one HTTPS POST to ``api.resend.com/emails``
with ``Authorization: Bearer $RESEND_API_KEY``. No Resend SDK — keeps the
dependency surface minimal and the failure modes easy to read.
"""

from __future__ import annotations

import httpx

from sane_core.auth.email import MagicLinkProvider

RESEND_API_URL = "https://api.resend.com/emails"


class ResendMagicLinkProvider(MagicLinkProvider):
    """Send the sign-in link via Resend's REST API."""

    def __init__(self, *, api_key: str, email_from: str) -> None:
        self._api_key = api_key
        self._email_from = email_from

    async def send(self, to: str, link: str) -> None:
        """POST one transactional email containing the sign-in link.

        Raises :class:`httpx.HTTPError` on any non-2xx response. The
        caller catches and logs without exposing failure to the visitor
        (FR-009).
        """
        await self.send_message(
            to,
            subject="Your sign-in link",
            text=_render_text(link),
            html=_render_html(link),
        )

    async def send_message(self, to: str, *, subject: str, text: str, html: str) -> None:
        """POST one transactional email. Raises :class:`httpx.HTTPError` on non-2xx."""
        payload = {
            "from": self._email_from,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                RESEND_API_URL,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Accept": "application/json",
                },
            )
            resp.raise_for_status()


def _render_html(link: str) -> str:
    """Render the email HTML body. Plain on purpose — friendly fallback if HTML strips."""
    return (
        f'<p>Click to sign in:</p><p><a href="{link}">{link}</a></p>'
        "<p>This link expires in 15 minutes and can only be used once.</p>"
    )


def _render_text(link: str) -> str:
    """Render the email plain-text body."""
    return f"Click to sign in: {link}\n\nThis link expires in 15 minutes and can only be used once."
