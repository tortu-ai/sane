# SPDX-License-Identifier: Apache-2.0
"""Network helpers shared by features that fetch user-supplied URLs."""

from sane_core.net.url_guard import UnsafeURLError, check_outbound_url

__all__ = ["UnsafeURLError", "check_outbound_url"]
