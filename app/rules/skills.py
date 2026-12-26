SKILL_TO_ABILITY = {
    "acrobatics": "dexterity",
    "animal_care": "wisdom",
    "analysis": "intelligence",
    "athletics": "strength",
    "bullying": "charisma",
    "deception": "charisma",
    "discernment": "wisdom",
    "history": "intelligence",
    "magic": "intelligence",
    "medicine": "wisdom",
    "mindfulness": "wisdom",
    "nature": "intelligence",
    "performance": "charisma",
    "persuasion": "charisma",
    "religion": "intelligence",
    "reticence": "dexterity",
    "sleight_of_hand": "dexterity",
    "survival": "wisdom",
}


def calculate_modifier(score: int) -> int:
    return (score - 10) // 2


def calculate_skill_bonuses(
    modifiers: dict[str, int], proficiency: int, skills: dict
) -> dict[str, int]:
    result = {}
    for skill, ability in SKILL_TO_ABILITY.items():
        info = skills.get(skill)
        bonus = modifiers[ability]
        if isinstance(info, dict):
            if info.get("proficient"):
                bonus += proficiency
            bonus += info.get("bonus", 0)
        elif isinstance(info, (int, float)):
            # Numeric bonuses are the original sheet format.
            bonus += int(info)
        result[skill] = bonus
    return result


def passive_wisdom(bonuses: dict[str, int]) -> int:
    return 10 + bonuses["mindfulness"]
