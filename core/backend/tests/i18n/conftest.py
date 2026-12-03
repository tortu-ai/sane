"""Every translations test starts and ends with freshly loaded string files."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from sane_core.i18n.catalog import reset_catalogs


@pytest.fixture(autouse=True)
def _fresh_catalogs() -> Iterator[None]:
    reset_catalogs()
    yield
    reset_catalogs()
