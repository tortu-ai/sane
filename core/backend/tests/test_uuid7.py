"""UUIDv7 ids (data model decision 5)."""

from __future__ import annotations

import time
import uuid

from sane_core.auth.models import User
from sane_core.database import new_uuid, uuid7


def test_uuid7_has_version_and_variant() -> None:
    value = uuid7()
    assert value.version == 7
    assert value.variant == uuid.RFC_4122


def test_uuid7_carries_the_current_millisecond() -> None:
    before = time.time_ns() // 1_000_000
    value = uuid7()
    after = time.time_ns() // 1_000_000
    assert before <= value.int >> 80 <= after


def test_uuid7_sorts_by_time_and_is_unique() -> None:
    first = uuid7()
    time.sleep(0.002)
    second = uuid7()
    assert str(first) < str(second)
    assert len({uuid7() for _ in range(2000)}) == 2000


def test_new_uuid_is_a_v7_string() -> None:
    value = new_uuid()
    assert len(value) == 36
    assert uuid.UUID(value).version == 7


def test_models_default_to_v7() -> None:
    default = User.__table__.c.id.default
    assert default is not None
    assert uuid.UUID(default.arg(None)).version == 7
