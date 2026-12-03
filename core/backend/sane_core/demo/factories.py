# SPDX-License-Identifier: Apache-2.0
"""Fake values for Sane's own demo rows, made with polyfactory (and Faker).

Every builder takes the run's seed, so the same seed gives the same names and
posts each time. Apps write their own factories the same way and seed them
with ``DemoContext.seed`` (see docs/DEMO.md).
"""

from __future__ import annotations

import re

from faker import Faker
from polyfactory import PostGenerated, Use
from polyfactory.factories.pydantic_factory import ModelFactory
from pydantic import BaseModel

from sane_core.content.models import PostStatus
from sane_core.content.schemas import PostCreate

_FAKER = Faker("en_US")
_NOT_SLUG = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    """Lower-case ``text`` and join its words with hyphens (``"Hi, there!"`` -> ``"hi-there"``)."""
    return _NOT_SLUG.sub("-", text.lower()).strip("-") or "post"


class DemoPerson(BaseModel):
    """The made-up parts of a demo user."""

    display_name: str


class DemoPersonFactory(ModelFactory[DemoPerson]):
    __faker__ = _FAKER
    __check_model__ = False

    display_name = Use(_FAKER.name)


def _title() -> str:
    return _FAKER.sentence(nb_words=5).rstrip(".")


def _body() -> str:
    return "\n\n".join(_FAKER.paragraphs(nb=3))


class DemoPostFactory(ModelFactory[PostCreate]):
    __faker__ = _FAKER
    __check_model__ = False

    title = Use(_title)
    slug = PostGenerated(lambda _name, values: slugify(values["title"]))
    summary = Use(lambda: _FAKER.sentence(nb_words=12))
    body_markdown = Use(_body)
    body_html = Use(str)
    status = Use(lambda: PostStatus.PUBLISHED)
    tags = Use(lambda: _FAKER.words(nb=2, unique=True))


def fake_people(seed: int, count: int) -> list[DemoPerson]:
    """``count`` made-up people, the same ones for the same ``seed``."""
    DemoPersonFactory.seed_random(seed)
    return DemoPersonFactory.batch(count)


def fake_posts(seed: int, count: int) -> list[PostCreate]:
    """``count`` published posts with distinct slugs, the same ones for the same ``seed``."""
    DemoPostFactory.seed_random(seed)
    posts = DemoPostFactory.batch(count)
    return [
        post.model_copy(update={"slug": f"{post.slug[:190]}-{number}"})
        for number, post in enumerate(posts, 1)
    ]
