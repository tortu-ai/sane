"""Sane's portable ASVS checks, run against Sane itself.

The checks live in ``sane_core.testing.asvs.checks`` so apps can run them too
(``core/docs/ASVS_Tests.md``). ``asvs_app`` is overridden in ``conftest.py``
with the suite's app on a fresh database.
"""

from sane_core.testing.asvs.checks import *  # noqa: F403
