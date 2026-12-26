XP_THRESHOLDS = [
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
]


def calculate_level(xp: int) -> int:
    # Old sheets can predate validation of non-negative XP.
    for level, threshold in enumerate(XP_THRESHOLDS[1:], start=1):
        if xp < threshold:
            return level
    return len(XP_THRESHOLDS)


def calculate_proficiency_bonus(level: int) -> int:
    if not 1 <= level <= 20:
        raise ValueError("Level must be between 1 and 20")
    return 2 + (level - 1) // 4
