"""Public build inputs and server-owned receipts for character calculations."""

from typing import Annotated, Literal, get_args
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from .rule_profiles import LibraryRef

Ability = Literal["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"]
Movement = Literal["walk", "swim", "climb", "fly"]
Combat = Literal["armour_class", "initiative"]
Stat = Ability | Movement | Combat
ABILITIES = get_args(Ability)
SPEEDS = get_args(Movement)
DEFAULTS = {
    **dict.fromkeys(ABILITIES, 10),
    "walk": 30,
    "swim": 0,
    "climb": 0,
    "fly": 0,
    "armour_class": 10,
    "initiative": 0,
}
COLUMNS = {
    **{key: f"{key}_score" for key in ABILITIES},
    "walk": "speed",
    "armour_class": "armour_class",
    "initiative": "initiative",
}
Number = Annotated[int, Field(strict=True, ge=-(2**31), lt=2**31)]
Delta = Annotated[int, Field(strict=True, gt=-(2**32), lt=2**32)]
Identifier = Annotated[int, Field(strict=True, ge=1, lt=2**31)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Operation = Literal[
    "ADD", "SUBTRACT", "SET", "EQUAL", "MULTIPLY", "DIVIDE", "SET_MIN", "SET_MAX", "OVERRIDE"
]


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RaceChoice(Inputs):
    id: Identifier
    version: Identifier
    subrace: UUID | None = None


class Modifier(Inputs):
    targets: tuple[Stat, ...] = Field(min_length=1, max_length=len(DEFAULTS))
    op: Operation
    value: Delta | Stat

    @model_validator(mode="after")
    def check_operands(self):
        if len(set(self.targets)) != len(self.targets):
            raise ValueError("Повтор параметра в эффекте")
        if self.op == "EQUAL":
            if not isinstance(self.value, str):
                raise ValueError("Для равенства укажите другой параметр")
        elif not isinstance(self.value, int):
            raise ValueError("Нужно целое число")
        elif self.op == "DIVIDE" and self.value <= 0:
            raise ValueError("Делитель должен быть положительным")
        return self


class HomebrewEffect(Modifier):
    id: UUID = Field(default_factory=uuid4)
    name: Label
    enabled: StrictBool = True


class Build(Inputs):
    base: dict[Stat, Number] = Field(default_factory=dict)
    race: RaceChoice | None = None
    manual: dict[Stat, Delta] = Field(default_factory=dict)
    effects: list[HomebrewEffect] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def unique_effects(self):
        if len({item.id for item in self.effects}) != len(self.effects):
            raise ValueError("Повтор экземпляра эффекта")
        return self


class Effect(Modifier):
    """IDs identify individual grants across targets. Only the server assigns origins."""

    key: str
    origin: Literal["race", "subrace", "homebrew", "manual", "equipment", "class", "spell"]
    source: str
    reference: LibraryRef | None = None
    article_source: str | None = None


class Value(BaseModel):
    own: Number
    effective: Number
    applied: tuple[str, ...]


class Ancestry(BaseModel):
    ref: LibraryRef
    name: str
    source: str
    size: str | None
    languages: list[str]
    traits: str


class Calculation(BaseModel):
    build: Build
    ancestry: Ancestry | None
    effects: list[Effect]
    values: dict[Stat, Value]

    def columns(self) -> dict:
        fields = {column: self.values[key].effective for key, column in COLUMNS.items()}
        if self.ancestry:
            fields["race"] = self.ancestry.name
        return fields
