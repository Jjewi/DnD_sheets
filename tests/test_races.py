CATALOG = "/library/races"


async def test_private_catalog_and_search(player):
    for name in ("Боблин", "Боблин лесной", "Эльф"):
        saved = await player.post(CATALOG, json={"name": name})
        assert saved.status_code == 201
    url = f"{CATALOG}/{saved.json()['id']}"
    found = (await player.get(CATALOG, params={"q": "БОБЛИН"})).json()
    assert found[0]["name"] == "Боблин"
    assert "article" not in found[0]
    assert (await player.get(CATALOG, params={"q": "боблн"})).json()[0]["name"] == "Боблин"
    assert (await player.get(CATALOG, params={"q": "%"})).json() == []
    assert len((await player.get(CATALOG + "?limit=1&offset=1")).json()) == 1
    other = {"username": "bob", "email": "bob@example.org", "password": "testing"}
    (await player.post("/users/register", json=other)).raise_for_status()
    login = await player.post("/users/login", data=other)
    player.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    assert (await player.get(CATALOG)).json() == []
    assert (await player.get(url + "?version=1")).status_code == 404
    assert (await player.put(url + "?version=1", json={"name": "new"})).status_code == 404


async def test_revision_and_subrace(player):
    article = {
        "name": "Боблин",
        "source": "Полевые записи",
        "mechanics": {
            "walk": 35,
            "size": "Средний",
            "bonuses": {"dexterity": 2, "wisdom": 1},
            "languages": ["Общий", "Боблинский", "Гоблинский"],
        },
        "subraces": [
            {
                "name": "Морской",
                "source": "Острова",
                "mechanics": {
                    "walk": 0,
                    "swim": 35,
                    "languages": ["Общий", "Морской"],
                    "bonuses": {"wisdom": 0},
                },
                "remove_languages": ["гоблинский"],
            }
        ],
    }
    first = (await player.post(CATALOG, json=article)).json()
    child = first["article"]["subraces"][0]
    assert first["inherited"][child["id"]] == {
        "walk": 0,
        "swim": 35,
        "size": "Средний",
        "bonuses": {"dexterity": 2, "wisdom": 0},
        "languages": ["Общий", "Боблинский", "Морской"],
    }
    url = f"{CATALOG}/{first['id']}"
    edited = first["article"] | {"name": "Боблины"}
    changed = (await player.put(url + "?version=1", json=edited)).json()
    assert changed["version"] == 2
    assert changed["article"]["subraces"][0] == child
    assert (await player.put(url + "?version=1", json=article)).status_code == 409
    assert (await player.get(url)).json() == changed
    assert (await player.get(url + "?version=1")).json() == first
    assert (await player.get(url + "?version=3")).status_code == 404


async def test_reject_invalid_article(player):
    child = {"name": "Морской", "id": "60e86dca-d766-474d-b50a-0923bcfe59b0"}
    for invalid in (
        {"name": " "},
        {"edition": "2024"},
        {"owner_id": 15},
        {"image": "https://example.org"},
        {"image": "data:image/jpeg;base64,xyz"},
        {"mechanics": {"walk": -1}},
        {"mechanics": {"bonuses": {"luck": 1}}},
        {"subraces": [child, child]},
        {"subraces": [child | {"subraces": [child]}]},
        {"subraces": [child | {"edition": "2024"}]},
    ):
        assert (await player.post(CATALOG, json={"name": "Лея"} | invalid)).status_code == 422
    assert (await player.get(CATALOG)).json() == []


async def test_profile_reference_checks_owner_revision_and_exact_subrace(player, connection):
    from uuid import UUID

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.crud import get_race_ref
    from app.models import Race
    from app.rule_profiles import LibraryRef, RuleProfile, SourceLimits
    from app.rules.availability import can_choose

    article = {
        "name": "Боблин",
        "source": "PHB",
        "subraces": [{"name": "Морской"}, {"name": "Лесной"}],
    }
    first = (await player.post(CATALOG, json=article)).json()
    race_id = first["id"]
    owner = await connection.scalar(select(Race.owner_id).where(Race.id == race_id))
    other_player = owner + 1
    sea, forest = (UUID(sub["id"]) for sub in first["article"]["subraces"])
    updated = await player.put(f"{CATALOG}/{race_id}?version=1", json={"name": "Боблин"})
    assert updated.status_code == 200
    async with AsyncSession(connection, join_transaction_mode="create_savepoint") as db:

        async def ref(subrace_id=None, version=1, user=owner):
            return await get_race_ref(
                db, owner_id=user, race_id=race_id, version=version, subrace_id=subrace_id
            )

        assert await ref(sea, user=other_player) is None
        assert await ref(sea, version=2) is None
        assert await ref(version=3) is None
        choice = await ref(sea)
        assert choice == LibraryRef(
            edition="5e14",
            category="subrace",
            version=1,
            owner_id=owner,
            article_id=race_id,
            variant_id=sea,
        )
        rules = RuleProfile(
            owner_id=owner,
            edition="5e14",
            limits=SourceLimits(books={"PHB"}),
            shared_choices=[choice],
        )
        assert can_choose(rules, choice, player_id=other_player)
        assert not can_choose(rules, await ref(forest), player_id=other_player)
        assert not can_choose(rules, await ref(), player_id=other_player)
