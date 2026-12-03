# SPDX-License-Identifier: Apache-2.0
"""Magic-link email delivery — provider ABC and registry.

The :class:`MagicLinkProvider` ABC is the seam FR-007 requires: providers
plug in via :func:`get_magic_link_provider`, which is selected by the
``MAGIC_LINK_PROVIDER`` config (``resend`` by default; ``console`` for
local dev). Swapping providers changes nothing user-facing.

Per research.md R4, the Resend implementation is a single ``httpx`` POST
— no SDK. The console provider exists only in non-production environments
and logs the link via stdlib ``logging`` at INFO level so dev/tests can
read the link out of the test log.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from sane_core.config import Settings, get_settings


class MagicLinkProvider(ABC):
    """Send a magic-link sign-in URL to an email address.

    Implementations MUST raise on delivery failure; the caller catches
    and logs without revealing the failure to the visitor (FR-009).
    """

    @abstractmethod
    async def send(self, to: str, link: str) -> None:
        """Send ``link`` to ``to``.

        Raises:
            Exception: any delivery failure (network, auth, recipient
                rejected). Caller MUST catch and route to the neutral 202
                response per FR-009 / FR-013.
        """

    async def send_message(self, to: str, *, subject: str, text: str, html: str) -> None:
        """Send any other transactional email (e.g. a group invite).

        The magic-link provider is the app's one configured sender, so other
        features reuse it rather than configuring a second one. Raises on any
        delivery failure, like :meth:`send`.
        """
        raise NotImplementedError  # pragma: no cover - every shipped provider overrides it


def get_magic_link_provider(settings: Settings | None = None) -> MagicLinkProvider:
    """Return the provider instance selected by configuration.

    Resolved lazily so tests can flip ``MAGIC_LINK_PROVIDER`` per case
    by clearing the Settings cache.
    """
    cfg = settings if settings is not None else get_settings()
    if cfg.magic_link_provider == "resend":
        # Deferred import — resend imports back via the package __init__
        # in a real Pythonpath, but keeping the inner import keeps the
        # consumer-touching providers off the import-time critical path.
        from sane_core.auth.email.resend import ResendMagicLinkProvider  # noqa: PLC0415

        return ResendMagicLinkProvider(
            api_key=cfg.resend_api_key,
            email_from=cfg.email_from,
        )
    if cfg.magic_link_provider == "console":
        from sane_core.auth.email.console import ConsoleMagicLinkProvider  # noqa: PLC0415

        return ConsoleMagicLinkProvider(email_from=cfg.email_from, settings=cfg)
    msg = f"Unknown MAGIC_LINK_PROVIDER: {cfg.magic_link_provider!r}"  # pragma: no cover
    raise ValueError(msg)  # pragma: no cover
