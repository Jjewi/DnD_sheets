import threading
from datetime import timedelta

from sqlalchemy import text

from app import auth, passwords


async def test_registration_login_and_profile(player, account, connection):
    profile = (await player.get("/users/me")).json()
    assert profile == {
        "id": profile["id"],
        "is_active": True,
        "email": account["email"],
        "username": account["username"],
    }
    stored = await connection.scalar(text("SELECT hashed_password FROM users"))
    assert stored != account["password"]
    assert stored.startswith("$argon2id$")
    assert await passwords.verify_and_update(account["password"], stored) == (True, None)


async def test_registration_validation_and_duplicates(client, account):
    for changes in ({"email": "invalid"}, {"username": "  "}, {"password": ""}):
        response = await client.post("/users/register", json=account | changes)
        assert response.status_code == 422

    response = await client.post("/users/register", json=account)
    assert response.status_code == 200
    assert set(response.json()) == {"id", "username", "email", "is_active"}
    for changes in ({"email": "other@example.org"}, {"username": "other"}):
        duplicate = await client.post("/users/register", json=account | changes)
        assert duplicate.status_code == 400


async def test_login_rejected(client, account):
    await client.post("/users/register", json=account)
    for changes in ({"username": "unknown"}, {"password": "incorrect"}):
        response = await client.post("/users/login", data=account | changes)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_auth_required(client):
    for url in ("/users/me", "/characters/"):
        assert (await client.get(url)).status_code == 401


async def test_invalid_sessions(player, account):
    for token in (
        "invalid",
        auth.create_access_token({}),
        auth.create_access_token({"sub": "unknown"}),
        auth.create_access_token({"sub": account["username"]}, timedelta(minutes=-1)),
    ):
        response = await player.get("/users/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


async def test_inactive_account(player, connection):
    await connection.execute(text("UPDATE users SET is_active = false WHERE username = 'alice'"))
    assert (await player.get("/characters/")).status_code == 400


async def test_passlib_login_contract(client, connection):
    # Generated with Passlib 1.7.4 and bcrypt 3.2.0 before the migration.
    legacy = "$2b$12$ehIujBaEafpHtt5UWAaVlefzFGD73h1BuFfghGuL07DhtEaV5laYO"
    await connection.execute(
        text(
            "INSERT INTO users (username,email,hashed_password,is_active) "
            "VALUES ('old','old@example.org',:hashed,true)"
        ),
        {"hashed": legacy},
    )
    credentials = {"username": "old", "password": "legacy-ёж"}
    stored = text("SELECT hashed_password FROM users WHERE username = 'old'")
    failed = await client.post("/users/login", data=credentials | {"password": "wrong"})
    assert failed.status_code == 401
    assert await connection.scalar(stored) == legacy
    response = await client.post("/users/login", data=credentials)
    assert response.status_code == 200
    token = response.json()
    assert set(token) == {"token_type", "access_token"}
    assert token["token_type"] == "bearer"
    headers = {"Authorization": f"Bearer {token['access_token']}"}
    assert (await client.get("/users/me", headers=headers)).json()["username"] == "old"
    upgraded = await connection.scalar(stored)
    assert upgraded.startswith("$argon2id$")
    assert (await client.post("/users/login", data=credentials)).status_code == 200
    assert await connection.scalar(stored) == upgraded


async def test_long_legacy_password_upgrades_with_full_utf8():
    legacy = "$2b$12$udXbnOUFqV8cS/0akBi5ce46PezzMyKLlogLE2gtlnu4QJET1O44O"
    password = "я" * 40
    valid, upgraded = await passwords.verify_and_update(password, legacy)
    assert valid and upgraded.startswith("$argon2id$")
    assert await passwords.verify_and_update(password, upgraded) == (True, None)
    assert await passwords.verify_and_update(password[:36], upgraded) == (False, None)


async def test_unknown_hash_is_rejected():
    assert await passwords.verify_and_update("wrong", "unknown") == (False, None)


async def test_password_work_runs_off_event_loop(monkeypatch):
    loop_thread = threading.get_ident()
    calls = []

    def record_worker(operation):
        def wrapped(*args):
            calls.append((operation.__name__, threading.get_ident()))
            return operation(*args)

        return wrapped

    for method in ("hash", "verify_and_update"):
        operation = getattr(passwords._passwords, method)
        monkeypatch.setattr(passwords._passwords, method, record_worker(operation))
    stored = await passwords.hash_password("example")
    assert await passwords.verify_and_update("example", stored) == (True, None)
    assert [name for name, _ in calls] == ["hash", "verify_and_update"]
    assert all(worker != loop_thread for _, worker in calls)
