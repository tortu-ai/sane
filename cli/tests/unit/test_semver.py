"""SemVer parse/compare tests (T005)."""

import pytest

from sane_cli.semver import SemVer

VALID = [
    "0.0.0",
    "0.1.0",
    "1.2.3",
    "10.20.30",
    "1.0.0-alpha",
    "1.0.0-alpha.1",
    "1.0.0-0.3.7",
    "1.0.0-x-y-z.--",
    "1.0.0-alpha+001",
    "1.0.0+20130313144700",
    "1.0.0-beta+exp.sha.5114f85",
]

INVALID = [
    "",
    "1",
    "1.2",
    "1.2.3.4",
    "v1.2.3",
    "01.2.3",
    "1.02.3",
    "1.2.03",
    "1.2.3-",
    "1.2.3-01",
    "1.2.3+",
    "1.2.3 ",
    " 1.2.3",
    "1.2.3-alpha..1",
    "a.b.c",
]


@pytest.mark.parametrize("value", VALID)
def test_valid_versions_parse(value):
    assert SemVer.is_valid(value)
    assert isinstance(SemVer.parse(value), SemVer)


@pytest.mark.parametrize("value", INVALID)
def test_invalid_versions_rejected(value):
    assert not SemVer.is_valid(value)
    with pytest.raises(ValueError):
        SemVer.parse(value)


def test_is_valid_rejects_non_strings():
    assert not SemVer.is_valid(123)
    assert not SemVer.is_valid(None)
    with pytest.raises(ValueError):
        SemVer.parse(123)  # type: ignore[arg-type]


# The canonical ordering table from semver.org §11.
ORDERING = [
    "1.0.0-alpha",
    "1.0.0-alpha.1",
    "1.0.0-alpha.beta",
    "1.0.0-beta",
    "1.0.0-beta.2",
    "1.0.0-beta.11",
    "1.0.0-rc.1",
    "1.0.0",
    "2.0.0",
    "2.1.0",
    "2.1.1",
]


def test_ordering_table():
    parsed = [SemVer.parse(value) for value in ORDERING]
    for earlier, later in zip(parsed, parsed[1:], strict=False):
        assert earlier < later
        assert later > earlier
        assert earlier != later
        assert earlier <= later


def test_build_metadata_ignored_in_precedence():
    assert SemVer.parse("1.0.0+abc") == SemVer.parse("1.0.0+xyz")
    assert not SemVer.parse("1.0.0+abc") < SemVer.parse("1.0.0+xyz")
    assert hash(SemVer.parse("1.0.0+abc")) == hash(SemVer.parse("1.0.0"))


def test_prerelease_shorter_set_sorts_first_when_prefix_equal():
    assert SemVer.parse("1.0.0-alpha") < SemVer.parse("1.0.0-alpha.1")
    assert not SemVer.parse("1.0.0-alpha.1") < SemVer.parse("1.0.0-alpha.1")


def test_numeric_identifiers_compare_numerically():
    assert SemVer.parse("1.0.0-alpha.2") < SemVer.parse("1.0.0-alpha.11")


def test_str_round_trip():
    for value in ("1.2.3", "1.0.0-alpha.1", "1.0.0-beta+exp.sha.5114f85"):
        assert str(SemVer.parse(value)) == value


def test_equality_with_other_types():
    assert SemVer.parse("1.0.0") != "1.0.0"
