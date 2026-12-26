from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from . import models, schemas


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


async def create_character(db: AsyncSession, character: schemas.CharacterCreate, user_id: int):
    db_character = models.Character(**character.model_dump(), owner_id=user_id)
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
    fields = changes.model_dump(exclude_unset=True, exclude={"version"})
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
