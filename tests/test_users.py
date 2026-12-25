from datetime import timedelta

from sqlalchemy import text

from app import auth


async def test_registration_login_and_profile(player, account, connection):
    profile = (await player.get("/users/me")).json()
    assert profile == {
        "id": profile["id"], "is_active": True,
        "email": account["email"], "username": account["username"],
    }
    stored = await connection.scalar(text("SELECT hashed_password FROM users"))
    assert stored != account["password"]
    assert auth.verify_password(account["password"], stored)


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
