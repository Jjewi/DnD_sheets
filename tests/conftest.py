"""Integration tests use a dedicated database and a transaction per test."""

import json
import os
import secrets
import subprocess
import sys

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# Never import the application with the developer's database or signing key.
os.environ["DATABASE_URL"] = "postgresql+asyncpg://127.0.0.1/dnd_test"
os.environ["SECRET_KEY"] = secrets.token_hex(32)

from app.database import get_db
from app.main import app


def test_database_url():
    url = os.getenv("TEST_DATABASE_URL")
    if url is None:
        # Reuse the local Compose credentials, never the application's database.
        config = subprocess.check_output(["docker", "compose", "config", "--format", "json"])
        service = json.loads(config)["services"]["db"]["environment"]
        return make_url(os.environ["DATABASE_URL"]).set(
            username=service["POSTGRES_USER"], password=service["POSTGRES_PASSWORD"]
        )
    parsed = make_url(url)
    if (parsed.drivername != "postgresql+asyncpg" or parsed.database != "dnd_test"
            or parsed.query):
        raise pytest.UsageError("TEST_DATABASE_URL must target postgresql+asyncpg ... /dnd_test without query parameters")
    return parsed


@pytest.fixture(scope="session")
def database_url():
    url = test_database_url()
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)},
        check=True,
    )
    return url


@pytest.fixture
async def connection(database_url):
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                assert await conn.scalar(text("select current_database()")) == "dnd_test"
                yield conn
            finally:
                assert transaction.is_active, "Application ended the outer transaction"
                await transaction.rollback()
                for table in ("users", "characters"):
                    assert not await conn.scalar(text(f"SELECT EXISTS (SELECT FROM {table})")), (
                        f"Expected an empty dnd_test.{table} after rollback"
                    )
    finally:
        await engine.dispose()


@pytest.fixture
def test_app(connection):
    # Each request gets a fresh session. commit() releases only its SAVEPOINT.
    sessions = async_sessionmaker(
        connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )

    async def override_db():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    try:
        yield app
    finally:
        del app.dependency_overrides[get_db]


@pytest.fixture
async def client(test_app):
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as api:
        yield api


@pytest.fixture
def account():
    return {"username": "alice", "email": "alice@example.org", "password": secrets.token_hex(12)}


@pytest.fixture
async def player(client, account):
    registration = await client.post("/users/register", json=account)
    registration.raise_for_status()
    login = await client.post("/users/login", data=account)
    login.raise_for_status()
    client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    return client
