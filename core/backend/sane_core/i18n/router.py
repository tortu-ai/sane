# SPDX-License-Identifier: Apache-2.0
"""The translations API, mounted at ``/api/v1/i18n``.

* ``GET /messages``: public. What the screens add on top of their own string
  files for one language: role and permission names, and every override an
  admin saved. Strings are no secret; the screens fetch this server-side.
* ``GET /overrides``, ``PUT`` / ``DELETE /overrides/{language}/{key}``: Sane
  super admins only. Each change is audited (``translation_override.set`` /
  ``.delete``) and takes effect in this worker at once, in others within
  ``I18N_OVERRIDES_REFRESH_SECONDS``.

Errors use the shared envelope; a bad language, key or placeholder is 422.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response, status
from pydantic import BaseModel, Field

from sane_core.access.deps import SaneAdmin
from sane_core.deps import DbSession
from sane_core.i18n import catalog
from sane_core.i18n import service as svc
from sane_core.i18n.languages import SUPPORTED_LANGUAGES
from sane_core.i18n.locale import language_of, negotiate, supported_locale
from sane_core.i18n.models import TranslationOverride
from sane_core.i18n.service import OVERRIDE_TEXT_MAX

router = APIRouter()


class Messages(BaseModel):
    locale: str = Field(description="The locale served, e.g. 'es-MX'.")
    language: str = Field(description="Its language, whose strings these are, e.g. 'es'.")
    languages: list[str] = Field(description="Every language Sane ships strings for.")
    machine_translated: bool = Field(
        description="True while Sane's strings in this language are an unchecked machine translation."
    )
    messages: dict[str, str] = Field(
        description="Dotted key -> text: role and permission names, then overrides (which win)."
    )


class OverrideIn(BaseModel):
    text: str = Field(min_length=1, max_length=OVERRIDE_TEXT_MAX)


class OverrideOut(BaseModel):
    id: str
    language: str
    key: str
    text: str
    file_text: str | None = Field(
        description="What the server's string files say for this key, if they know it."
    )
    created_at: datetime
    updated_at: datetime
    updated_by_id: str | None


class OverrideSaved(OverrideOut):
    created: bool


class OverrideList(BaseModel):
    items: list[OverrideOut]
    total: int


def _out(row: TranslationOverride) -> OverrideOut:
    return OverrideOut(
        id=row.id,
        language=row.language,
        key=row.key,
        text=row.text,
        file_text=catalog.file_text(row.key, row.language),
        created_at=row.created_at,
        updated_at=row.updated_at,
        updated_by_id=row.updated_by_id,
    )


@router.get("/messages", response_model=Messages, summary="Strings the screens add to their files")
async def messages(
    db: DbSession,
    locale: Annotated[str | None, Query(max_length=35)] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> Messages:
    """Role and permission names and the overrides for one language.

    ``locale`` picks it; without one (or one Sane doesn't ship), the
    ``Accept-Language`` header does, then English.
    """
    served = supported_locale(locale) or negotiate(accept_language) or "en"
    language = language_of(served)
    await svc.load_overrides(db)
    texts = svc.labels(language)
    rows = await svc.list_overrides(db, language=language)
    texts.update({row.key: row.text for row in rows})
    return Messages(
        locale=served,
        language=language,
        languages=list(SUPPORTED_LANGUAGES),
        machine_translated=catalog.is_machine_translated(language),
        messages=texts,
    )


@router.get("/overrides", response_model=OverrideList, summary="Admin: list overrides")
async def list_overrides(
    _admin: SaneAdmin,
    db: DbSession,
    language: Annotated[str | None, Query(max_length=35)] = None,
    prefix: Annotated[str | None, Query(max_length=200)] = None,
) -> OverrideList:
    rows = await svc.list_overrides(db, language=language, prefix=prefix)
    return OverrideList(items=[_out(row) for row in rows], total=len(rows))


@router.put(
    "/overrides/{language}/{key}",
    response_model=OverrideSaved,
    summary="Admin: set the text of one string in one language",
)
async def set_override(
    language: str, key: str, body: OverrideIn, admin: SaneAdmin, db: DbSession
) -> OverrideSaved:
    saved = await svc.set_override(db, language=language, key=key, text=body.text, actor=admin)
    await db.commit()
    row = saved.override
    catalog.put_override(row.language, row.key, row.text)
    return OverrideSaved(**_out(row).model_dump(), created=saved.created)


@router.delete(
    "/overrides/{language}/{key}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Admin: remove an override (the file's text shows again)",
)
async def delete_override(language: str, key: str, admin: SaneAdmin, db: DbSession) -> Response:
    await svc.delete_override(db, language=language, key=key, actor=admin)
    await db.commit()
    catalog.drop_override(svc.check_language(language), key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
