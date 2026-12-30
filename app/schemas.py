from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictBool,
    StrictInt,
    TypeAdapter,
    computed_field,
    field_validator,
)

from .calculation import Build, Calculation, Inputs, Number, Stat
from .rules.levels import calculate_level, calculate_proficiency_bonus
from .rules.skills import calculate_modifier, calculate_skill_bonuses, passive_wisdom


def non_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Must not be blank")
    return value


NonBlank = Annotated[str, AfterValidator(non_blank)]
PgInteger = Annotated[int, Field(ge=-(2**31), lt=2**31)]
Experience = Annotated[PgInteger, Field(ge=0)]


class SkillInput(BaseModel):
    proficient: StrictBool = False
    bonus: StrictInt = 0


# Accept the legacy numeric bonus as well as a structured skill.
skills_adapter = TypeAdapter(dict[str, SkillInput | StrictInt])


def validate_details(details: dict) -> dict:
    if "skills" in details:
        skills_adapter.validate_python(details["skills"])
    return details


DetailsInput = Annotated[dict[str, Any], AfterValidator(validate_details)]


# юзер
class UserBase(BaseModel):
    username: str
    email: EmailStr


class UserCreate(UserBase):
    username: NonBlank
    password: NonBlank


class User(UserBase):
    id: int
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


# персонаж основа
class Stats(BaseModel):
    experience: int = 0
    strength_score: PgInteger = 10
    dexterity_score: PgInteger = 10
    constitution_score: PgInteger = 10
    intelligence_score: PgInteger = 10
    wisdom_score: PgInteger = 10
    charisma_score: PgInteger = 10
    speed: PgInteger = 30
    armour_class: PgInteger = 10
    initiative: PgInteger = 0
    details: dict[str, Any] = Field(default_factory=dict)


class CharacterBase(Stats):
    name: str
    race: str | None = None
    class_name: str | None = None
    hp: PgInteger = 0
    inspiration: bool = False


class PreviewRequest(Inputs):
    build: Build
    edits: dict[Stat, Number] = Field(default_factory=dict)
    experience: Experience = 0
    skills: dict = Field(default_factory=dict)

    @field_validator("skills")
    @classmethod
    def validate_skills(cls, value):
        skills_adapter.validate_python(value)
        return value


class CharacterCreate(CharacterBase):
    build: Build | None = None
    name: NonBlank
    experience: Experience = 0
    details: DetailsInput = Field(default_factory=dict)


class CharacterUpdate(BaseModel):
    build: Build | None = None
    version: int | None = Field(default=None, strict=True, ge=1, lt=2**31)
    name: NonBlank | None = None
    race: str | None = None
    class_name: str | None = None
    experience: Experience | None = None
    hp: PgInteger | None = None
    strength_score: PgInteger | None = None
    dexterity_score: PgInteger | None = None
    constitution_score: PgInteger | None = None
    intelligence_score: PgInteger | None = None
    wisdom_score: PgInteger | None = None
    charisma_score: PgInteger | None = None
    armour_class: PgInteger | None = None
    speed: PgInteger | None = None
    initiative: PgInteger | None = None
    inspiration: bool | None = None
    details: DetailsInput | None = None

    @field_validator("*", mode="before")
    @classmethod
    def reject_invalid_nulls(cls, value, info):
        # Omitted fields are left untouched. Only these two can be cleared.
        if value is None and info.field_name not in {"race", "class_name"}:
            raise ValueError("Field cannot be null")
        return value


class ComputedStats(Stats):
    # Вычисляемые поля основные
    @computed_field
    @property
    def level(self) -> int:
        return calculate_level(self.experience)

    @computed_field
    @property
    def proficiency_bonus(self) -> int:
        return calculate_proficiency_bonus(self.level)

    # Модификаторы характеристик вычисляемые поля
    @computed_field
    @property
    def strength_modifier(self) -> int:
        return calculate_modifier(self.strength_score)

    @computed_field
    @property
    def dexterity_modifier(self) -> int:
        return calculate_modifier(self.dexterity_score)

    @computed_field
    @property
    def constitution_modifier(self) -> int:
        return calculate_modifier(self.constitution_score)

    @computed_field
    @property
    def intelligence_modifier(self) -> int:
        return calculate_modifier(self.intelligence_score)

    @computed_field
    @property
    def wisdom_modifier(self) -> int:
        return calculate_modifier(self.wisdom_score)

    @computed_field
    @property
    def charisma_modifier(self) -> int:
        return calculate_modifier(self.charisma_score)

    @computed_field
    @property
    def ability_modifiers(self) -> dict[str, int]:
        return {
            "strength": self.strength_modifier,
            "dexterity": self.dexterity_modifier,
            "constitution": self.constitution_modifier,
            "intelligence": self.intelligence_modifier,
            "wisdom": self.wisdom_modifier,
            "charisma": self.charisma_modifier,
        }

    @computed_field
    @property
    def passive_wisdom(self) -> int:
        return passive_wisdom(self.skill_bonuses)

    @computed_field
    @property
    def skill_bonuses(self) -> dict[str, int]:
        return calculate_skill_bonuses(
            self.ability_modifiers, self.proficiency_bonus, self.details.get("skills", {})
        )


class Preview(ComputedStats):
    calculation: Calculation


class Character(CharacterBase, ComputedStats):
    id: int
    owner_id: int
    version: int = 1
    calculation: Calculation | None = None
    calculation_warning: str | None = None


class Token(BaseModel):
    access_token: str
    token_type: str
