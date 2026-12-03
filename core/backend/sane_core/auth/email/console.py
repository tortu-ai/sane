# SPDX-License-Identifier: Apache-2.0
"""Console provider — logs the magic-link instead of sending it.

For local development and tests only. Refuses to instantiate in
production (``settings.is_production``) — the startup gate in
``config.py`` also rejects ``MAGIC_LINK_PROVIDER=console`` in prod, but
the runtime check here is belt-and-braces against a misconfigured
deployment.
"""

from __future__ import annotations

import logging

from sane_core.auth.email import MagicLinkProvider
from sane_core.config import Settings

logger = logging.getLogger(__name__)


class ConsoleMagicLinkProvider(MagicLinkProvider):
    """Log the magic link at INFO level instead of emailing it."""

    def __init__(self, *, email_from: str, settings: Settings) -> None:
        if settings.is_production:
            msg = (
                "ConsoleMagicLinkProvider refuses to instantiate in production. "
                "Set MAGIC_LINK_PROVIDER=resend (or another real sender)."
            )
            raise RuntimeError(msg)
        self._email_from = email_from

    async def send(self, to: str, link: str) -> None:
        """Log the link in a format dev/tests can grep."""
        logger.info(
            "auth.magic_link.console_send from=%s to=%s link=%s",
            self._email_from,
            to,
            link,
        )

    async def send_message(self, to: str, *, subject: str, text: str, html: str) -> None:
        """Log the message (subject and text body) instead of sending it."""
        logger.info(
            "auth.email.console_send from=%s to=%s subject=%s text=%s",
            self._email_from,
            to,
            subject,
            text,
        )
