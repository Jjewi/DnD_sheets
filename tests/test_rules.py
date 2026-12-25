import pytest

from app.schemas import Character
from app.utils.level_table import calculate_level, calculate_proficiency_bonus


@pytest.mark.parametrize("level,xp", enumerate([
    0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
    85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000,
], start=1))
def test_level_boundaries(level, xp):
    if xp:
        assert calculate_level(xp - 1) == level - 1
    assert calculate_level(xp) == calculate_level(xp + 1) == level
    assert calculate_proficiency_bonus(level) == 2 + (level - 1) // 4


def test_modifiers_and_skills():
    sheet = Character(
        id=1, owner_id=1, name="Боблин", experience=6500,
        strength_score=1, dexterity_score=9, constitution_score=10,
        intelligence_score=11, wisdom_score=14, charisma_score=20,
        details={"skills": {
            "mindfulness": {"proficient": True, "bonus": 1},
            "athletics": {"bonus": -1},
            "magic": 2,
        }},
    )
    assert sheet.ability_modifiers == {
        "strength": -5, "dexterity": -1, "constitution": 0,
        "intelligence": 0, "wisdom": 2, "charisma": 5,
    }
    assert len(sheet.skill_bonuses) == 18
    assert sheet.skill_bonuses["athletics"] == -6
    assert sheet.skill_bonuses["magic"] == 2
    assert sheet.skill_bonuses["mindfulness"] == 6
    assert sheet.passive_wisdom == 16


def test_legacy_numeric_perception_bonus():
    sheet = Character(id=1, owner_id=1, name="Эльф", details={"skills": {"mindfulness": 2}})
    assert sheet.passive_wisdom == 12
