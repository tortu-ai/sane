# SPDX-License-Identifier: Apache-2.0
"""Translation overrides: list, set and delete them, and keep workers in step.

Plain async service functions over an :class:`AsyncSession`; they flush but
never commit, so the caller owns the transaction. Once the transaction has
committed, the caller puts the change into this worker's in-memory layer
(:func:`sane_core.i18n.catalog.put_override` / ``drop_override``); other
workers pick it up on their next :func:`run_override_refresh_loop` pass.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.access.registry import get_access_registry
from sane_core.audit.service import record_audit
from sane_core.auth.models import User
from sane_core.errors import NotFoundError, ValidationError
from sane_core.i18n import catalog
from sane_core.i18n.languages import SUPPORTED_LANGUAGES
from sane_core.i18n.locale import DEFAULT_LOCALE
from sane_core.i18n.models import TranslationOverride

logger = logging.getLogger(__name__)

OVERRIDE_TEXT_MAX = 4000


def check_language(language: str) -> str:
    """*language* as a shipped language code (``"ES"`` -> ``"es"``), or 422."""
    cleaned = language.strip().lower()
    if cleaned not in SUPPORTED_LANGUAGES:
        raise ValidationError(
            key="sane.error.translation_language_unsupported",
            params={"language": language, "languages": ", ".join(SUPPORTED_LANGUAGES)},
        )
    return cleaned


def check_key(key: str) -> str:
    """*key* if it is a dotted string key, or 422."""
    if not catalog.is_valid_key(key):
        raise ValidationError(key="sane.error.translation_key_invalid", params={"key": key})
    return key


def check_text(key: str, text: str) -> str:
    """Refuse a text that would break a string Sane fills in itself.

    For a key the server's string files know, the text may only use the
    ``{name}`` placeholders the English text uses. Keys only the screens
    know (their ICU messages) are passed through as given.
    """
    base = catalog.file_text(key, DEFAULT_LOCALE)
    if base is None:
        return text
    wrong = sorted(
        set(catalog.unsafe_fields(text)) | (catalog.placeholders(text) - catalog.placeholders(base))
    )
    if wrong:
        raise ValidationError(
            key="sane.error.translation_placeholders",
            params={"names": ", ".join("{" + name + "}" for name in wrong)},
        )
    return text


async def list_overrides(
    db: AsyncSession, *, language: str | None = None, prefix: str | None = None
) -> list[TranslationOverride]:
    """Every override, by language then key; optionally one language or key prefix."""
    query = select(TranslationOverride).order_by(
        TranslationOverride.language, TranslationOverride.key
    )
    if language is not None:
        query = query.where(TranslationOverride.language == check_language(language))
    if prefix:
        query = query.where(TranslationOverride.key.startswith(prefix, autoescape=True))
    return list((await db.execute(query)).scalars())


async def _get(db: AsyncSession, language: str, key: str) -> TranslationOverride | None:
    result = await db.execute(
        select(TranslationOverride).where(
            TranslationOverride.language == language, TranslationOverride.key == key
        )
    )
    return result.scalar_one_or_none()


@dataclass(frozen=True)
class SavedOverride:
    override: TranslationOverride
    created: bool


async def set_override(
    db: AsyncSession, *, language: str, key: str, text: str, actor: User
) -> SavedOverride:
    """Make *key* read *text* in *language*, adding or replacing the override.

    Records ``translation_override.set`` with the language and the string's
    key under ``"string"`` (the audit log drops any detail named ``key``).
    The text itself stays out of the audit row.
    """
    language = check_language(language)
    key = check_key(key)
    text = check_text(key, text)
    row = await _get(db, language, key)
    created = row is None
    if row is None:
        row = TranslationOverride(language=language, key=key, text=text, updated_by_id=actor.id)
        db.add(row)
    else:
        row.text = text
        row.updated_by_id = actor.id
    await db.flush()
    await record_audit(
        db,
        action="translation_override.set",
        actor=actor,
        target_kind="translation_override",
        target_id=row.id,
        details={"language": language, "string": key, "created": created},
    )
    return SavedOverride(row, created)


async def delete_override(db: AsyncSession, *, language: str, key: str, actor: User) -> None:
    """Remove the override, so the string files' text shows again. 404 if none."""
    language = check_language(language)
    row = await _get(db, language, check_key(key))
    if row is None:
        raise NotFoundError(key="sane.error.translation_override_not_found")
    row_id = row.id
    await db.delete(row)
    await db.flush()
    await record_audit(
        db,
        action="translation_override.delete",
        actor=actor,
        target_kind="translation_override",
        target_id=row_id,
        details={"language": language, "string": key},
    )


async def load_overrides(db: AsyncSession) -> int:
    """Replace this worker's override layer with the table's rows; return the count."""
    rows = (await db.execute(select(TranslationOverride))).scalars().all()
    mapping: dict[str, dict[str, str]] = {}
    for row in rows:
        mapping.setdefault(row.language, {})[row.key] = row.text
    catalog.set_overrides(mapping)
    return len(rows)


async def run_override_refresh_loop(
    sessionmaker: async_sessionmaker[AsyncSession], *, interval_seconds: float
) -> None:
    """Reload the overrides now and then every *interval_seconds*, until cancelled.

    A failed load is logged and the worker keeps the overrides it has.
    """
    while True:
        try:
            async with sessionmaker() as session:
                await load_overrides(session)
        except SQLAlchemyError:
            logger.warning("i18n.overrides.refresh_failed", exc_info=True)
        await asyncio.sleep(interval_seconds)


def labels(locale: str) -> dict[str, str]:
    """Every registered role's and permission's name in *locale*, by label key.

    A label with no string anywhere shows its role or permission key.
    """
    registry = get_access_registry()
    specs = [*registry.roles, *registry.permissions]
    return {
        spec.label_key: catalog.translate(spec.label_key, locale, default=spec.key)
        for spec in specs
    }
