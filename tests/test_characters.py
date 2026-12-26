from sqlalchemy import event, text


async def test_commit_is_visible_to_next_request_only_inside_test(player, database_url):
    from sqlalchemy.ext.asyncio import create_async_engine

    created = await player.post("/characters/", json={"name": "Лея"})
    assert created.status_code == 201
    assert (await player.get("/characters/")).json() == [created.json()]
    # A separate PostgreSQL connection must see neither committed object.
    observer = create_async_engine(database_url)
    try:
        async with observer.connect() as conn:
            assert await conn.scalar(text("SELECT count(*) FROM users")) == 0
            assert await conn.scalar(text("SELECT count(*) FROM characters")) == 0
    finally:
        await observer.dispose()


async def test_character_lifecycle(player):
    profile = (await player.get("/users/me")).json()
    details = {"skills": {"mindfulness": {"proficient": True}}, "notes": "Ключ от башни"}
    response = await player.post(
        "/characters/",
        json={
            "name": "Лира",
            "race": "Эльф",
            "class_name": "Маг",
            "details": details,
            "experience": 6499,
            "wisdom_score": 14,
            "speed": 0,
            "hp": 1,
            "initiative": -1,
        },
    )
    assert response.status_code == 201
    sheet = response.json()
    assert sheet["owner_id"] == profile["id"]
    assert (sheet["level"], sheet["proficiency_bonus"], sheet["passive_wisdom"]) == (4, 2, 14)
    url = f"/characters/{sheet['id']}"
    assert (await player.get(url)).json() == sheet

    changed = await player.put(url, json={"experience": 6500, "hp": 0, "race": None})
    assert changed.status_code == 200
    updated = (await player.get(url)).json()
    assert updated == changed.json()
    assert updated["race"] is None
    assert updated["class_name"] == "Маг"
    assert updated["speed"] == updated["hp"] == 0
    assert updated["initiative"] == -1
    assert updated["details"] == details
    assert (updated["level"], updated["proficiency_bonus"], updated["passive_wisdom"]) == (5, 3, 15)

    deleted = await player.delete(url)
    assert deleted.status_code == 204 and deleted.content == b""
    assert (await player.get("/characters/")).json() == []
    assert (await player.get(url)).status_code == 404
    assert (await player.put(url, json={"hp": 3})).status_code == 404
    assert (await player.delete(url)).status_code == 404


async def test_only_owner_can_access_sheet(player):
    original = (await player.post("/characters/", json={"name": "Искра"})).json()
    url = f"/characters/{original['id']}"
    other = {"username": "bob", "email": "bob@example.org", "password": "another-test-password"}
    (await player.post("/users/register", json=other)).raise_for_status()
    login = await player.post("/users/login", data=other)
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert (await player.get("/characters/", headers=headers)).json() == []
    assert (await player.get(url, headers=headers)).status_code == 404
    assert (await player.put(url, headers=headers, json={"hp": 99})).status_code == 404
    assert (await player.delete(url, headers=headers)).status_code == 404
    assert (await player.get(url)).json() == original


async def test_invalid_sheet_never_persisted(player):
    for changes in (
        {"experience": -1},
        {"name": "  "},
        {"experience": 2**31},
        {"details": {"skills": []}},
        {"details": {"skills": {"magic": {"bonus": "x"}}}},
    ):
        response = await player.post("/characters/", json={"name": "Лея"} | changes)
        assert response.status_code == 422, changes
    assert (await player.get("/characters/")).json() == []


async def test_invalid_partial_updates_leave_original_intact(player):
    original = (await player.post("/characters/", json={"name": "Лея"})).json()
    url = f"/characters/{original['id']}"
    for changes in (
        {"experience": -1},
        {"name": None},
        {"speed": None},
        {"inspiration": None},
        {"details": None},
        {"details": {"skills": None}},
    ):
        response = await player.put(url, json=changes)
        assert response.status_code == 422, changes
        assert (await player.get(url)).json() == original


async def test_pagination(player):
    for name in ("Яр", "Ада", "Рен"):
        (await player.post("/characters/", json={"name": name})).raise_for_status()
    page = await player.get("/characters/?skip=1&limit=1")
    assert [row["name"] for row in page.json()] == ["Ада"]
    assert (await player.get("/characters/?skip=3")).json() == []
    assert (await player.get("/characters/?limit=100")).status_code == 200
    for params in ("skip=-1", "limit=-1", "limit=0", "limit=101"):
        assert (await player.get("/characters/?" + params)).status_code == 422


async def test_mutations_load_character_once(player, connection):
    created = await player.post("/characters/", json={"name": "Лира"})
    url = f"/characters/{created.json()['id']}"
    reads = []

    def record_read(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT") and "FROM characters" in statement:
            reads.append(statement)

    event.listen(connection.sync_connection, "before_cursor_execute", record_read)
    try:
        assert (await player.put(url, json={"hp": 8})).status_code == 200
        assert len(reads) == 1
        reads.clear()
        assert (await player.delete(url)).status_code == 204
        assert len(reads) == 1
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", record_read)


async def test_stale_sheet_cannot_overwrite_newer_save(player):
    original = (await player.post("/characters/", json={"name": "Лея", "hp": 10})).json()
    url = f"/characters/{original['id']}"
    version = original["version"]
    saved = await player.put(url, json={"hp": 5, "version": version})
    assert saved.json()["version"] == version + 1
    conflict = await player.put(url, json={"hp": 10, "speed": 35, "version": version})
    assert conflict.status_code == 409
    assert (await player.get(url)).json() == saved.json()
