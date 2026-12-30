"""Separate connections are required to observe PostgreSQL commit races."""

import asyncio
import secrets

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import crud, models, passwords, schemas
from app.database import get_db
from app.main import app


@pytest.fixture
async def independent_sessions(database_url):
    engine = create_async_engine(database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    tag = secrets.token_hex(10)

    async def override():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override
    try:
        yield sessions, tag, engine
    finally:
        del app.dependency_overrides[get_db]
        async with sessions.begin() as db:
            ours = models.User.username.in_([tag, tag + "b"])
            owners = select(models.User.id).where(ours)
            await db.execute(delete(models.Character).where(models.Character.owner_id.in_(owners)))
            await db.execute(delete(models.User).where(ours))
        await engine.dispose()


@pytest.mark.parametrize("duplicate", ["username", "email"])
async def test_concurrent_registration(independent_sessions, monkeypatch, duplicate):
    _, tag, engine = independent_sessions
    account = {"username": tag, "email": f"{tag}@example.org", "password": secrets.token_hex(12)}
    other = account | {
        "username": tag + "b",
        "email": f"{tag}b@example.org",
        duplicate: account[duplicate],
    }
    gate = asyncio.Barrier(2)
    held = []
    original = passwords.hash_password

    async def simultaneous(password):
        await asyncio.wait_for(gate.wait(), timeout=5)
        held.append(engine.pool.checkedout())
        return await original(password)

    monkeypatch.setattr(passwords, "hash_password", simultaneous)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as api:
        responses = await asyncio.gather(
            *(api.post("/users/register", json=data) for data in (account, other))
        )
        assert sorted(r.status_code for r in responses) == [200, 400]
        conflict = next(r for r in responses if r.status_code == 400)
        assert conflict.json()["detail"] == f"{duplicate.capitalize()} already registered"
        assert held == [0, 0]


async def test_update_returns_concurrent_changes(independent_sessions):
    sessions, tag, _ = independent_sessions
    async with sessions.begin() as setup:
        owner = models.User(username=tag, email=f"{tag}@example.org", hashed_password="unused")
        sheet = models.Character(name=tag, hp=10, owner=owner)
        setup.add(sheet)
    async with sessions() as first, sessions() as second:
        a = await crud.get_character(first, sheet.id, owner.id)
        b = await crud.get_character(second, sheet.id, owner.id)
        await crud.update_character(first, a, schemas.CharacterUpdate(hp=5))
        saved = await crud.update_character(second, b, schemas.CharacterUpdate(speed=35))
        assert (saved.hp, saved.speed) == (5, 35)


async def test_login_releases_connection_before_verification(independent_sessions, monkeypatch):
    _, tag, engine = independent_sessions
    account = {"username": tag, "email": f"{tag}@example.org", "password": secrets.token_hex(12)}
    original = passwords.verify_and_update

    async def verify(password, stored):
        assert engine.pool.checkedout() == 0
        return await original(password, stored)

    monkeypatch.setattr(passwords, "verify_and_update", verify)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
        (await api.post("/users/register", json=account)).raise_for_status()
        (await api.post("/users/login", data=account)).raise_for_status()


async def test_only_one_writer_can_save_the_same_version(independent_sessions):
    sessions, tag, _ = independent_sessions
    async with sessions.begin() as setup:
        owner = models.User(username=tag, email=f"{tag}@example.org", hashed_password="unused")
        sheet = models.Character(name=tag, hp=10, owner=owner)
        setup.add(sheet)
    async with sessions() as first, sessions() as second:
        a = await crud.get_character(first, sheet.id, owner.id)
        b = await crud.get_character(second, sheet.id, owner.id)
        results = await asyncio.gather(
            crud.update_character(first, a, schemas.CharacterUpdate(hp=5, version=1)),
            crud.update_character(second, b, schemas.CharacterUpdate(hp=6, version=1)),
        )
        assert results.count(None) == 1
        winner = next(row for row in results if row is not None)
        assert winner.version == 2
        async with sessions() as observer:
            stored = await crud.get_character(observer, sheet.id, owner.id)
            assert (stored.hp, stored.version) == (winner.hp, 2)


async def test_stale_legacy_update_cannot_split_a_calculation(independent_sessions):
    from app.calculation import Build

    sessions, tag, _ = independent_sessions
    async with sessions.begin() as setup:
        owner = models.User(username=tag, email=f"{tag}@example.org", hashed_password="unused")
        sheet = models.Character(name=tag, owner=owner)
        setup.add(sheet)
    async with sessions() as first, sessions() as second:
        before = await crud.get_character(first, sheet.id, owner.id)
        stale = await crud.get_character(second, sheet.id, owner.id)
        change = schemas.CharacterUpdate(version=1, build=Build(base={"walk": 35}))
        result = await crud.update_character(first, before, change)
        assert result.calculation["values"]["walk"]["effective"] == result.speed == 35
        assert await crud.update_character(second, stale, schemas.CharacterUpdate(speed=20)) is None
        hp = await crud.update_character(second, stale, schemas.CharacterUpdate(hp=12))
        assert (hp.hp, hp.speed, hp.version) == (12, 35, 3)
        assert hp.calculation == result.calculation
