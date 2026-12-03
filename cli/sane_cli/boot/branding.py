"""STAGE 2 branding seam — documented stub, NOT built in stage 1 (#548).

The README/branding step (Doug: "use the streetcred and dressing tool set to
polish the readme on build ... build a temporary project icon and perhaps a
GitHub header image") is STAGE 2. It depends on the parallel branding-MCP build
(``branding-mcp-additions-need-260713.md``): the ``dress_*`` renames plus two
new tools ``sane boot`` will call directly —

* ``brand_repo`` — checks for an existing icon; if none, builds a genAI prompt
  from the project's own description and generates a real logo + hero image,
  auditioned in chat, operator-approved before commit.
* ``brand_app`` — name/TLD/availability brainstorming; stops at an availability
  report (never buys a domain).

Two stage-2 invariants recorded here so the stage-2 builder inherits them:

* **Bundled gate.** sane boot's build-approval gate and ``brand_repo``'s
  ``apply=true`` review gate are ONE decision ticket at build time, not two
  stacked operator clicks (spec).
* **Lazy ``brand/`` (open-question #6).** sane boot must NOT pre-scaffold an
  empty ``brand/`` folder; it is populated only when ``brand_repo`` actually
  generates something. Stage 1 honors this by never creating ``brand/`` — the
  hook below is a no-op.
* **Honest streetcred badges.** Not-yet-earned status badges render an honest
  "not yet earned" placeholder — never a genAI'd compliance badge.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class BrandingResult:
    applied: bool
    note: str


def run_branding(target: Path, *, apply: bool = False) -> BrandingResult:
    """STAGE 2 hook — deferred. Stage 1 no-op (never scaffolds ``brand/``).

    When stage 2 lands this calls ``brand_repo``/``brand_app`` behind the bundled
    build-approval gate. Calling with ``apply=True`` before then is a programmer
    error, so it raises rather than silently pretending to brand.
    """
    if apply:
        raise NotImplementedError(
            "brand_repo/brand_app are STAGE 2 (branding-MCP additions); not built in #548 stage 1."
        )
    return BrandingResult(applied=False, note="branding deferred to stage 2 (brand/ stays lazy)")
