from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from . import crud, models, passwords, schemas
from .config import AuthSettings
from .database import Session

settings = AuthSettings()
ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")


async def register_user(db: AsyncSession, user: schemas.UserCreate) -> models.User:
    hashed = await passwords.hash_password(user.password)
    created = await crud.create_user(db, user, hashed)
    if created is not None:
        return created
    # The unique indexes decide the race. Only look up the message after a conflict.
    if await crud.get_user_by_username(db, user.username):
        raise HTTPException(status_code=400, detail="Username already registered")
    raise HTTPException(status_code=400, detail="Email already registered")


async def authenticate_user(db: AsyncSession, username: str, password: str) -> models.User | None:
    user = await crud.get_user_by_username(db, username)
    # expire_on_commit=False keeps the loaded credentials while releasing the connection.
    await db.commit()
    if user is None:
        return None
    valid, replacement = await passwords.verify_and_update(password, user.hashed_password)
    if not valid:
        return None
    if replacement:
        await crud.upgrade_password(db, user, replacement)
    return user


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    claims = {**data, "exp": datetime.now(UTC) + expires_delta}
    return jwt.encode(claims, settings.secret_key.get_secret_value(), algorithm=ALGORITHM)


async def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: Session):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        raise credentials_exception from exc
    user = await crud.get_user_by_username(db, username=payload["sub"])
    if user is None:
        raise credentials_exception
    return user


async def get_current_active_user(current_user: Annotated[models.User, Depends(get_current_user)]):
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


ActiveUser = Annotated[models.User, Depends(get_current_active_user)]
