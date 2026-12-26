from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import case, func, or_, select, update

from ..auth import ActiveUser
from ..database import Session
from ..models import Race, RaceRevision
from ..races import RaceArticle, RaceSummary, RaceView, view

router = APIRouter(prefix="/library/races", tags=["races"])
RaceId = Annotated[int, Path(ge=1, lt=2**31)]
Version = Annotated[int, Query(ge=1, lt=2**31)]


def normalize(name: str) -> str:
    return name.strip().casefold().replace("ё", "е")


def head(article: RaceArticle) -> dict:
    return {
        "name": article.name,
        "search_name": normalize(article.name),
        "edition": article.edition,
        "source": article.source,
    }


@router.get("", response_model=list[RaceSummary])
async def catalog(
    db: Session,
    user: ActiveUser,
    q: Annotated[str, Query(max_length=120)] = "",
    offset: Annotated[int, Query(ge=0, lt=2**31)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    stmt = select(Race).where(Race.owner_id == user.id)
    term = normalize(q)
    if term:
        name = Race.search_name
        match = name.contains(term, autoescape=True)
        if len(term) >= 3:
            match = or_(match, name.bool_op("%")(term))
        stmt = stmt.where(match).order_by(
            case((name == term, 0), (name.startswith(term, autoescape=True), 1), else_=2),
            func.similarity(name, term).desc(),
        )
    return (
        await db.scalars(stmt.order_by(Race.search_name, Race.id).offset(offset).limit(limit))
    ).all()


@router.get("/{race_id}")
async def read(
    race_id: RaceId, db: Session, user: ActiveUser, version: Version | None = None
) -> RaceView:
    revision = await db.scalar(
        select(RaceRevision)
        .join(Race)
        .where(
            Race.id == race_id,
            Race.owner_id == user.id,
            RaceRevision.version == (Race.version if version is None else version),
        )
    )
    if revision is None:
        raise HTTPException(404, "Раса или версия не найдена")
    return view(race_id, revision.version, RaceArticle.model_validate(revision.article))


async def snapshot(db: Session, race_id: int, version: int, article: RaceArticle) -> RaceView:
    db.add(RaceRevision(race_id=race_id, version=version, article=article.model_dump(mode="json")))
    await db.commit()
    return view(race_id, version, article)


@router.post("", status_code=201)
async def create(article: RaceArticle, db: Session, user: ActiveUser) -> RaceView:
    race = Race(**head(article), owner_id=user.id, version=1)
    db.add(race)
    await db.flush()
    return await snapshot(db, race.id, 1, article)


@router.put("/{race_id}")
async def edit(
    race_id: RaceId, version: Version, article: RaceArticle, db: Session, user: ActiveUser
) -> RaceView:
    owned = (Race.id == race_id, Race.owner_id == user.id)
    current = await db.scalar(
        update(Race)
        .where(*owned, Race.version == version)
        .values(**head(article), version=Race.version + 1)
        .returning(Race.version)
    )
    if current is None:
        if await db.scalar(select(Race.id).where(*owned)) is None:
            raise HTTPException(404, "Раса не найдена")
        raise HTTPException(409, "Статья уже изменена. Скопируйте правки и откройте её заново.")
    return await snapshot(db, race_id, current, article)
