from pydantic import (
    AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StrictBool, StrictInt,
    TypeAdapter, computed_field, field_validator,
)
from typing import Annotated, Optional, Dict, Any
from .utils.level_table import calculate_level, calculate_proficiency_bonus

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


DetailsInput = Annotated[Dict[str, Any], AfterValidator(validate_details)]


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
class CharacterBase(BaseModel):
    name: str
    race: Optional[str] = None
    class_name: Optional[str] = None
    experience: int = 0
    hp: PgInteger = 0
    strength_score: PgInteger = 10
    dexterity_score: PgInteger = 10
    constitution_score: PgInteger = 10
    intelligence_score: PgInteger = 10
    wisdom_score: PgInteger = 10
    charisma_score: PgInteger = 10
    armour_class: PgInteger = 10
    speed: PgInteger = 30
    initiative: PgInteger = 0
    inspiration: bool = False
    details: Dict[str, Any] = Field(default_factory=dict)

class CharacterCreate(CharacterBase):
    name: NonBlank
    experience: Experience = 0
    details: DetailsInput = Field(default_factory=dict)

class CharacterUpdate(BaseModel):
    name: Optional[NonBlank] = None
    race: Optional[str] = None
    class_name: Optional[str] = None
    experience: Optional[Experience] = None
    hp: Optional[PgInteger] = None
    strength_score: Optional[PgInteger] = None
    dexterity_score: Optional[PgInteger] = None
    constitution_score: Optional[PgInteger] = None
    intelligence_score: Optional[PgInteger] = None
    wisdom_score: Optional[PgInteger] = None
    charisma_score: Optional[PgInteger] = None
    armour_class: Optional[PgInteger] = None
    speed: Optional[PgInteger] = None
    initiative: Optional[PgInteger] = None
    inspiration: Optional[bool] = None
    details: Optional[DetailsInput] = None

    @field_validator("*", mode="before")
    @classmethod
    def reject_invalid_nulls(cls, value, info):
        # Omitted fields are left untouched. Only these two can be cleared.
        if value is None and info.field_name not in {"race", "class_name"}:
            raise ValueError("Field cannot be null")
        return value

class Character(CharacterBase):
    id: int
    owner_id: int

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
        return (self.strength_score - 10) // 2

    @computed_field
    @property
    def dexterity_modifier(self) -> int:
        return (self.dexterity_score - 10) // 2

    @computed_field
    @property
    def constitution_modifier(self) -> int:
        return (self.constitution_score - 10) // 2

    @computed_field
    @property
    def intelligence_modifier(self) -> int:
        return (self.intelligence_score - 10) // 2

    @computed_field
    @property
    def wisdom_modifier(self) -> int:
        return (self.wisdom_score - 10) // 2

    @computed_field
    @property
    def charisma_modifier(self) -> int:
        return (self.charisma_score - 10) // 2

    @computed_field
    @property
    def ability_modifiers(self) -> Dict[str, int]:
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
        return 10 + self.skill_bonuses["mindfulness"]

    @computed_field
    @property
    def skill_bonuses(self) -> Dict[str, int]:
        skill_to_ability = {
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
            "survival": "wisdom"
        }
        skills_data = self.details.get("skills", {})
        result = {}
        for skill, ability in skill_to_ability.items():
            skill_info = skills_data.get(skill, {})
            if isinstance(skill_info, dict):
                proficient = skill_info.get("proficient", False)
                extra_bonus = skill_info.get("bonus", 0)
            else:
                proficient = False
                extra_bonus = int(skill_info) if isinstance(skill_info, (int, float)) else 0

            modifier = getattr(self, f"{ability}_modifier")
            bonus = modifier + (self.proficiency_bonus if proficient else 0) + extra_bonus
            result[skill] = bonus
        return result



class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
