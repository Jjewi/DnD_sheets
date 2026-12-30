"""Resolve references exclusively from an authenticated owner's versioned library."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import models
from .races import RaceArticle, Subrace
from .rule_profiles import LibraryRef


async def get_race_revision(
    db: AsyncSession, *, owner_id: int, race_id: int, version: int | None
) -> models.RaceRevision | None:
    race, revision = models.Race, models.RaceRevision
    return await db.scalar(
        select(revision)
        .join(race)
        .where(
            race.id == race_id,
            race.owner_id == owner_id,
            revision.version == (race.version if version is None else version),
        )
    )


async def load_race(
    db: AsyncSession, *, owner_id: int, race_id: int, version: int, subrace_id: UUID | None
) -> tuple[LibraryRef, RaceArticle, Subrace | None] | None:
    revision = await get_race_revision(db, owner_id=owner_id, race_id=race_id, version=version)
    if revision is None:
        return None
    article = RaceArticle.model_validate(revision.article)
    sub = next((s for s in article.subraces if s.id == subrace_id), None)
    if subrace_id is not None and sub is None:
        return None
    ref = LibraryRef(
        owner_id=owner_id,
        edition=article.edition,
        category="race" if sub is None else "subrace",
        article_id=race_id,
        version=revision.version,
        variant_id=subrace_id,
    )
    return ref, article, sub
