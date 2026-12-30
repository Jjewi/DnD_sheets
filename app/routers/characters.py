from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from .. import crud, models, schemas
from ..auth import ActiveUser
from ..builds import BuildError, compute, restore_legacy
from ..database import Session

router = APIRouter(prefix="/characters", tags=["characters"])


async def owned_character(
    character_id: int, db: Session, current_user: ActiveUser
) -> models.Character:
    character = await crud.get_character(db, character_id, current_user.id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return character


OwnedCharacter = Annotated[models.Character, Depends(owned_character)]


@router.get("/", response_model=list[schemas.Character])
async def read_characters(
    db: Session,
    current_user: ActiveUser,
    skip: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
):
    return await crud.get_characters_by_user(db, user_id=current_user.id, skip=skip, limit=limit)


@router.post("/", response_model=schemas.Character, status_code=status.HTTP_201_CREATED)
async def create_character(
    character: schemas.CharacterCreate, db: Session, current_user: ActiveUser
):
    try:
        return await crud.create_character(db=db, character=character, user_id=current_user.id)
    except BuildError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/preview")
async def preview(
    request: schemas.PreviewRequest, db: Session, current_user: ActiveUser
) -> schemas.Preview:
    try:
        result = await compute(db, current_user.id, request.build, request.edits)
    except BuildError as exc:
        raise HTTPException(422, str(exc)) from exc
    return schemas.Preview(
        calculation=result,
        experience=request.experience,
        details={"skills": request.skills},
        **result.columns(),
    )


@router.get("/{character_id}", response_model=schemas.Character)
async def read_character(character: OwnedCharacter, db: Session):
    return await restore_legacy(db, character)


@router.put("/{character_id}", response_model=schemas.Character)
async def update_character(
    character_update: schemas.CharacterUpdate, character: OwnedCharacter, db: Session
):
    try:
        saved = await crud.update_character(db, character, character_update)
    except BuildError as exc:
        raise HTTPException(422, str(exc)) from exc
    if saved is None:
        raise HTTPException(
            status_code=409,
            detail="Лист уже изменён или удалён. Скопируйте свои правки и откройте лист заново.",
        )
    return saved


@router.delete("/{character_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_character(character: OwnedCharacter, db: Session):
    await crud.delete_character(db, character)
