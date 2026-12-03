# SPDX-License-Identifier: Apache-2.0
"""Translation overrides: wording fixes an admin saves without a release.

One row replaces one string in one language. It wins over the string files of
Sane and of every app (the key says whose string it is), in the screens and in
the API's error messages. Deleting the row brings the file's text back.
"""

from __future__ import annotations

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.database import Base, TimestampMixin, UUIDMixin


class TranslationOverride(Base, UUIDMixin, TimestampMixin):
    """The text one string should read in one language."""

    __tablename__ = "translation_overrides"
    __table_args__ = (UniqueConstraint("language", "key"),)

    # A language Sane ships strings for ("en", "es", "fr").
    language: Mapped[str] = mapped_column(String(35), nullable=False)
    # The string's key, as in the string files ("sane.login.title").
    key: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    def __repr__(self) -> str:
        return f"<TranslationOverride {self.language}:{self.key}>"
