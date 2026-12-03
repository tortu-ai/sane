# SPDX-License-Identifier: Apache-2.0
"""Maps plugin errors, on Sane's shared error envelope."""

from __future__ import annotations

from sane_core.errors import NotFoundError, SaneError, ValidationError


class LayerNotFoundError(NotFoundError):
    """No layer is registered under that id."""


class FeedError(SaneError):
    """A layer's feed could not be fetched or read, and nothing is cached."""

    slug = "feed_unavailable"
    status = 502


class CheckInputError(ValidationError):
    """A point or route check got input it can't use."""
