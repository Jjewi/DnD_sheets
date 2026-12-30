from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from . import models, schemas
from .builds import BuildError, compute
from .calculation import COLUMNS
from .library import load_race
from .rule_profiles import LibraryRef


async def get_user_by_username(db: AsyncSession, username: str):
    result = await db.execute(select(models.User).where(models.User.username == username))
    return result.scalar_one_or_none()


async def create_user(db: AsyncSession, user: schemas.UserCreate, hashed_password: str):
    stmt = (
        insert(models.User)
        .values(username=user.username, email=user.email, hashed_password=hashed_password)
        .on_conflict_do_nothing()
        .returning(models.User)
    )
    created = await db.scalar(stmt)
    await db.commit()
    return created


async def upgrade_password(db: AsyncSession, user: models.User, replacement: str):
    # A concurrent change must never be overwritten by a delayed rehash.
    await db.execute(
        update(models.User)
        .where(models.User.id == user.id, models.User.hashed_password == user.hashed_password)
        .values(hashed_password=replacement)
    )
    await db.commit()


async def get_character(db: AsyncSession, character_id: int, user_id: int):
    result = await db.execute(
        select(models.Character).where(
            models.Character.id == character_id, models.Character.owner_id == user_id
        )
    )
    return result.scalar_one_or_none()


async def get_characters_by_user(db: AsyncSession, user_id: int, skip: int = 0, limit: int = 100):
    result = await db.execute(
        select(models.Character)
        .where(models.Character.owner_id == user_id)
        .order_by(models.Character.id)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def sheet_fields(
    db: AsyncSession,
    user_id: int,
    payload: schemas.CharacterCreate | schemas.CharacterUpdate,
    previous: models.Character | None = None,
) -> dict:
    fields = payload.model_dump(exclude_unset=previous is not None, exclude={"build", "version"})
    if payload.build is None:
        if "library_race" in fields.get("details", {}):
            raise BuildError("Обновите редактор. Для выбора расы используйте build.race")
        if (
            previous is not None
            and previous.calculation
            and (set(COLUMNS.values()).intersection(fields) or "race" in fields)
        ):
            raise BuildError("Для изменения расчётных полей передайте build и версию листа")
        return fields

    if previous is not None and payload.version is None:
        raise BuildError("Для пересчёта укажите версию листа")
    result = await compute(db, user_id, payload.build)
    fields.update(result.columns())
    fields["calculation"] = result.model_dump(mode="json")
    if (
        previous is not None
        and not result.ancestry
        and ((previous.calculation or {}).get("ancestry") or "library_race" in previous.details)
    ):
        fields.setdefault("race", None)
    if "details" not in fields and previous is not None and "library_race" in previous.details:
        fields["details"] = dict(previous.details)
    if "details" in fields:
        fields["details"].pop("library_race", None)
    return fields


async def create_character(db: AsyncSession, character: schemas.CharacterCreate, user_id: int):
    fields = await sheet_fields(db, user_id, character)
    db_character = models.Character(**fields, owner_id=user_id)
    db.add(db_character)
    await db.commit()
    return db_character


async def update_character(
    db: AsyncSession, character: models.Character, changes: schemas.CharacterUpdate
):
    table = models.Character
    stmt = update(table).where(table.id == character.id, table.owner_id == character.owner_id)
    if changes.version is not None:
        stmt = stmt.where(table.version == changes.version)
    fields = await sheet_fields(db, character.owner_id, changes, character)
    # A legacy writer must not overwrite newly materialized totals.
    if changes.build is None and (set(COLUMNS.values()).intersection(fields) or "race" in fields):
        stmt = stmt.where(table.calculation.is_(None))
    stmt = (
        stmt.values(**fields, version=table.version + 1)
        .returning(table)
        .execution_options(populate_existing=True, synchronize_session=False)
    )
    saved = await db.scalar(stmt)
    await db.commit()
    return saved


async def delete_character(db: AsyncSession, character: models.Character) -> None:
    await db.delete(character)
    await db.commit()


async def get_race_ref(
    db: AsyncSession, *, owner_id: int, race_id: int, version: int, subrace_id: UUID | None = None
) -> LibraryRef | None:
    """Pin one choice from the authenticated owner's library, never the whole article."""
    record = await load_race(
        db, owner_id=owner_id, race_id=race_id, version=version, subrace_id=subrace_id
    )
    return record[0] if record else None
