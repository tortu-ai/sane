"""The sane-core version this sane-cli release scaffolds (research R2/R6).

The scaffold template set — including the foundational Alembic migration
snapshot — targets exactly this sane-core release. Bumped once per
sane-cli release as part of the "bump the pin" task; never mutated at
runtime (Constitution III / FR-003).

sane-core lives in the Sane monorepo: each release is tagged
``core/v<X.Y.Z>`` and the installable package sits under ``core/backend``.
"""

SANE_CORE_PIN = "1.0.0"

SANE_CORE_REPO = "tortu-community/sane"
SANE_CORE_GIT_URL = "https://github.com/tortu-community/sane"
#: Monorepo tags are per component; sane-core's are ``core/v<X.Y.Z>``.
SANE_CORE_TAG_PREFIX = "core/v"
#: Where the sane-core package lives inside the monorepo.
SANE_CORE_SUBDIR = "core/backend"


def sane_core_tag(version: str) -> str:
    """The git tag of sane-core *version* (``1.2.3`` -> ``core/v1.2.3``)."""
    return f"{SANE_CORE_TAG_PREFIX}{version}"


def version_from_tag(tag: object) -> str | None:
    """The version in a sane-core tag, or None for any other component's tag.

    ``core/v1.2.3`` -> ``1.2.3``; ``cli/v2.0.0``, ``v1.2.3`` -> None.
    """
    tag = str(tag or "")
    if not tag.startswith(SANE_CORE_TAG_PREFIX):
        return None
    return tag[len(SANE_CORE_TAG_PREFIX) :]


def sane_core_pip_spec(version: str) -> str:
    """A PEP 508 requirement installing sane-core *version* from the monorepo."""
    return (
        f"sane-core @ git+{SANE_CORE_GIT_URL}@{sane_core_tag(version)}"
        f"#subdirectory={SANE_CORE_SUBDIR}"
    )
