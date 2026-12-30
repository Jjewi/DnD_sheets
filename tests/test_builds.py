from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app.models import Character

PREVIEW = "/characters/preview"


async def race(client):
    data = {
        "name": "Боблин",
        "traits": "Тёмное зрение",
        "mechanics": {
            "walk": 35,
            "size": "Средний",
            "bonuses": {"dexterity": 2, "wisdom": 1},
            "languages": ["Общий"],
        },
        "subraces": [
            {
                "name": "Морской",
                "mechanics": {"swim": "walk", "fly": 10, "climb": 0, "bonuses": {"wisdom": 0}},
            }
        ],
    }
    r = await client.post("/library/races", json=data)
    r.raise_for_status()
    entry = r.json()
    return {"id": entry["id"], "version": 1, "subrace": entry["article"]["subraces"][0]["id"]}


def custom(targets, op, value):
    return {"id": str(uuid4()), "targets": targets, "op": op, "name": "Тест", "value": value}


async def test_grants_persist_and_change_without_compounding(player):
    choice = await race(player)
    build = {"race": choice, "base": {"dexterity": 13, "walk": 0}, "manual": {"dexterity": 3}}
    r = await player.post(
        "/characters/",
        json={
            "name": "Лея",
            "build": build,
            "dexterity_score": 99,
            "speed": 99,
            "race": "Обман",
            "details": {"notes": "оставить", "skills": {"acrobatics": {"proficient": True}}},
        },
    )
    r.raise_for_status()
    sheet = r.json()
    url = f"/characters/{sheet['id']}"
    calc = sheet["calculation"]
    assert (sheet["race"], sheet["speed"], sheet["dexterity_score"], sheet["wisdom_score"]) == (
        "Морской",
        35,
        18,
        10,
    )
    assert sheet["skill_bonuses"]["acrobatics"] == 6
    assert calc["ancestry"]["traits"] == "Тёмное зрение"
    assert calc["ancestry"]["languages"] == ["Общий"]
    assert calc["ancestry"]["ref"]["variant_id"] == choice["subrace"]
    assert calc["values"]["swim"]["effective"] == 35
    assert calc["values"]["fly"]["effective"] == 10
    assert calc["values"]["climb"]["effective"] == 0
    effects = {e["key"]: e for e in calc["effects"]}
    assert effects["race:wisdom"]["origin"] == "subrace"
    assert effects["race:dexterity"]["source"] == "Боблин"
    assert effects["race:dexterity"]["reference"]["variant_id"] is None
    assert effects["race:swim"]["reference"]["variant_id"] == choice["subrace"]
    assert effects["manual:dexterity"]["origin"] == "manual"
    assert (await player.get(url)).json() == sheet
    assert (await player.put(url, json={"build": build})).status_code == 422
    assert (await player.put(url, json={"speed": 88})).status_code == 422
    changed = await player.put(
        f"/library/races/{choice['id']}?version=1",
        json={"name": "Лесной", "mechanics": {"walk": 0, "bonuses": {"dexterity": -1}}},
    )
    changed.raise_for_status()
    unchanged = (await player.put(url, json={"build": calc["build"], "version": 1})).json()
    assert unchanged["calculation"] == calc
    assert (await player.put(url, json={"build": build, "version": 1})).status_code == 409
    build["race"] = {"id": choice["id"], "version": 2}
    latest = (await player.put(url, json={"build": build, "version": 2})).json()
    assert (latest["race"], latest["dexterity_score"], latest["speed"]) == ("Лесной", 15, 0)
    build["race"] = None
    removed = (await player.put(url, json={"build": build, "version": 3})).json()
    assert (removed["race"], removed["speed"], removed["dexterity_score"]) == (None, 0, 16)
    assert removed["details"]["notes"] == "оставить"
    assert (await player.put(url, json={"hp": 5})).json()["calculation"] == removed["calculation"]


async def test_edit_base_or_delta_and_multi_target_preview(player):
    choice = await race(player)
    slow = custom(["walk", "swim"], "SUBTRACT", 10)
    gloves = custom(["strength"], "OVERRIDE", 19)
    build = {"base": {"strength": 21}, "race": choice, "effects": [slow, gloves]}
    edits = {"swim": 30, "walk": 30, "dexterity": 15, "intelligence": 9}
    r = await player.post(PREVIEW, json={"build": build, "edits": edits})
    r.raise_for_status()
    data = r.json()
    assert data["strength_score"] == 19 and data["strength_modifier"] == 4
    calc = data["calculation"]
    assert calc["values"]["strength"]["own"] == 21
    assert calc["build"]["manual"] == {"walk": 5, "dexterity": 3}
    assert calc["build"]["base"]["intelligence"] == 9
    assert calc["values"]["swim"]["effective"] == 30
    calc["build"]["effects"][1]["enabled"] = False
    second = (
        await player.post(PREVIEW, json={"build": calc["build"], "edits": {"dexterity": 12}})
    ).json()
    assert second["strength_modifier"] == 5
    assert second["calculation"]["build"]["manual"] == {"walk": 5}
    assert (await player.get("/characters/")).json() == []


async def test_bad_or_foreign_sources_rejected(player):
    choice = await race(player)
    other = {"username": "other", "password": "testing", "email": "other@example.org"}
    (await player.post("/users/register", json=other)).raise_for_status()
    login = (await player.post("/users/login", data=other)).json()
    denied = await player.post(
        PREVIEW,
        headers={"Authorization": "Bearer " + login["access_token"]},
        json={"build": {"race": choice}},
    )
    assert denied.status_code == 422
    effect = custom(["walk"], "ADD", 1)
    for build in [
        {"effects": [effect, effect]},
        {"effects": [effect | {"origin": "race"}]},
        {"effects": [custom(["strength"], "ADD", 2**31)]},
        {"effects": [custom(["fly"], "EQUAL", "swim"), custom(["swim"], "EQUAL", "fly")]},
        {"race": choice | {"version": 2}},
        {"race": choice | {"mechanics": {"walk": 1000}}},
        {"race": choice | {"subrace": str(uuid4())}},
    ]:
        assert (
            await player.post("/characters/", json={"name": "Лея", "build": build})
        ).status_code == 422
    assert (
        await player.post("/characters/", json={"name": "Лея", "details": {"library_race": choice}})
    ).status_code == 422
    assert (await player.get("/characters/")).json() == []
    cyclic = {
        "name": "Тест",
        "mechanics": {"swim": "fly"},
        "subraces": [{"name": "А", "mechanics": {"fly": "swim"}}],
    }
    assert (await player.post("/library/races", json=cyclic)).status_code == 422


@pytest.mark.parametrize("broken", [False, True])
async def test_legacy_read_is_lossless_and_conversion_waits_for_save(player, connection, broken):
    choice = await race(player)
    response = await player.post(
        "/characters/",
        json={"name": "Старый", "race": "Морской", "dexterity_score": 17, "speed": 30},
    )
    key = response.json()["id"]
    url = f"/characters/{key}"
    old = choice | {
        "baseSpeed": 0,
        "applied": {
            k: {"base": 13 if k == "dexterity" else 10}
            for k in response.json()["ability_modifiers"]
        },
    }
    legacy = {"notes": "запись", "library_race": {} if broken else old}
    await connection.execute(update(Character).where(Character.id == key).values(details=legacy))
    data = (await player.get(url)).json()
    assert data["version"] == 1 and data["dexterity_score"] == 17
    assert await connection.scalar(select(Character.calculation).where(Character.id == key)) is None
    if broken:
        assert data["calculation"] is None and data["calculation_warning"]
        return
    build = data["calculation"]["build"]
    assert build["manual"] == {"dexterity": 2, "walk": -5}
    saved = (await player.put(url, json={"build": build, "version": 1})).json()
    assert saved["calculation"] == data["calculation"]
    assert saved["details"] == {"notes": "запись"}
