import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.rules.levels import calculate_level, calculate_proficiency_bonus
from app.rules.skills import calculate_modifier, calculate_skill_bonuses, passive_wisdom
from app.schemas import Character


@pytest.mark.parametrize(
    "level,xp",
    list(
        enumerate(
            [
                0,
                300,
                900,
                2700,
                6500,
                14000,
                23000,
                34000,
                48000,
                64000,
                85000,
                100000,
                120000,
                140000,
                165000,
                195000,
                225000,
                265000,
                305000,
                355000,
            ],
            start=1,
        )
    ),
)
def test_level_boundaries(level, xp):
    if xp:
        assert calculate_level(xp - 1) == level - 1
    assert calculate_level(xp) == calculate_level(xp + 1) == level
    assert calculate_proficiency_bonus(level) == 2 + (level - 1) // 4


def test_modifiers_and_skills():
    sheet = Character(
        id=1,
        owner_id=1,
        name="Боблин",
        experience=6500,
        strength_score=1,
        dexterity_score=9,
        constitution_score=10,
        intelligence_score=11,
        wisdom_score=14,
        charisma_score=20,
        details={
            "skills": {
                "mindfulness": {"proficient": True, "bonus": 1},
                "athletics": {"bonus": -1},
                "magic": 2,
            }
        },
    )
    assert sheet.ability_modifiers == {
        "strength": -5,
        "dexterity": -1,
        "constitution": 0,
        "intelligence": 0,
        "wisdom": 2,
        "charisma": 5,
    }
    assert len(sheet.skill_bonuses) == 18
    assert sheet.skill_bonuses["athletics"] == -6
    assert sheet.skill_bonuses["magic"] == 2
    assert sheet.skill_bonuses["mindfulness"] == 6
    assert sheet.passive_wisdom == 16


def test_legacy_numeric_perception_bonus():
    sheet = Character(id=1, owner_id=1, name="Эльф", details={"skills": {"mindfulness": 2}})
    assert sheet.passive_wisdom == 12


@pytest.mark.parametrize("level", [-1, 0, 21, 100])
def test_invalid_level(level):
    with pytest.raises(ValueError, match="^Level must be between 1 and 20$"):
        calculate_proficiency_bonus(level)


@given(st.integers(0, 2**31 - 1), st.integers(0, 2**31 - 1))
def test_experience_never_reduces_level(x, y):
    assert 1 <= calculate_level(min(x, y)) <= calculate_level(max(x, y)) <= 20


@given(st.integers(-(2**31), 2**31 - 1))
def test_modifier_rounds_down(score):
    modifier = calculate_modifier(score)
    assert 10 + 2 * modifier <= score < 12 + 2 * modifier


def test_all_skill_abilities_and_legacy_bonuses():
    modifiers = {
        "strength": 1,
        "dexterity": 2,
        "constitution": 3,
        "intelligence": 4,
        "wisdom": 5,
        "charisma": 6,
    }
    skills = {
        "acrobatics": {"proficient": True},
        "analysis": {"bonus": -1},
        "mindfulness": {"proficient": False, "bonus": 2},
        "history": 3,
        "medicine": 2.5,
        "magic": None,
    }
    bonuses = calculate_skill_bonuses(modifiers, 4, skills)
    assert bonuses == {
        "acrobatics": 6,
        "animal_care": 5,
        "analysis": 3,
        "athletics": 1,
        "bullying": 6,
        "deception": 6,
        "discernment": 5,
        "history": 7,
        "magic": 4,
        "medicine": 7,
        "mindfulness": 7,
        "nature": 4,
        "performance": 6,
        "persuasion": 6,
        "religion": 4,
        "reticence": 2,
        "sleight_of_hand": 2,
        "survival": 5,
    }
    assert passive_wisdom(bonuses) == 17
