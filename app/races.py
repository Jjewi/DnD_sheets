"""A race and its one level of subraces are edited as a single revision."""

import base64
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .calculation import SPEEDS, Ability, Movement

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20000)]
Speed = Annotated[int, Field(strict=True, ge=0, le=10000)]
Bonus = Annotated[int, Field(strict=True, ge=-100, le=100)]
Languages = Annotated[list[Name], Field(max_length=100)]


class LibraryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Mechanics(LibraryModel):
    size: (
        Literal["Крошечный", "Маленький", "Средний", "Большой", "Огромный", "Громадный"] | None
    ) = None
    walk: Speed | Movement | None = None
    swim: Speed | Movement | None = None
    climb: Speed | Movement | None = Field(default=None, exclude_if=lambda v: v is None)
    fly: Speed | Movement | None = Field(default=None, exclude_if=lambda v: v is None)
    bonuses: dict[Ability, Bonus] = Field(default_factory=dict)
    languages: Languages = Field(default_factory=list)


class Entry(LibraryModel):
    name: Name
    source: Name = "Homebrew"
    edition: Literal["5e14"] = "5e14"
    image: str = Field(default="", max_length=700000)
    traits: Text = ""
    mechanics: Mechanics = Field(default_factory=Mechanics)

    @field_validator("image")
    @classmethod
    def raster_only(cls, image: str) -> str:
        if image:
            prefix, _, data = image.partition(",")
            if prefix != "data:image/jpeg;base64" or not base64.b64decode(
                data, validate=True
            ).startswith(b"\xff\xd8\xff"):
                raise ValueError("Ожидается изображение JPEG")
        return image


class Subrace(Entry):
    id: UUID = Field(default_factory=uuid4)
    description: Text = ""
    remove_languages: Languages = Field(default_factory=list)


class RaceArticle(Entry):
    appearance: Text = ""
    behavior: Text = ""
    factions: Text = ""
    religion: Text = ""
    names: Text = ""
    subraces: list[Subrace] = Field(default_factory=list, max_length=24)

    @model_validator(mode="after")
    def check_subraces(self):
        if len({s.id for s in self.subraces}) != len(self.subraces):
            raise ValueError("Повтор идентификатора подвида")
        if len(self.image) + sum(len(s.image) for s in self.subraces) > 4000000:
            raise ValueError("Уменьшите суммарный размер изображений")
        # A child may complete a dependency cycle that neither half has on its own.
        for mechanics in [self.mechanics, *(resolve(self.mechanics, s) for s in self.subraces)]:
            for start in SPEEDS:
                path = []
                key = start
                while isinstance(key, str):
                    if key in path:
                        raise ValueError("Цикл скоростей: " + " → ".join([*path, key]))
                    path.append(key)
                    key = getattr(mechanics, key)
        return self


class RaceSummary(BaseModel):
    id: int
    version: int
    name: str
    edition: str
    source: str


class RaceView(BaseModel):
    id: int
    version: int
    article: RaceArticle
    inherited: dict[UUID, Mechanics]


def resolve(base: Mechanics, sub: Subrace) -> Mechanics:
    """Subrace values replace individual bonuses and speeds, including explicit zero."""
    changes = sub.mechanics
    removed = {name.casefold() for name in sub.remove_languages}
    languages = {name.casefold(): name for name in base.languages if name.casefold() not in removed}
    languages.update({name.casefold(): name for name in changes.languages})
    overrides = changes.model_dump(exclude_none=True, exclude={"bonuses", "languages"})
    return base.model_copy(
        update={
            **overrides,
            "bonuses": base.bonuses | changes.bonuses,
            "languages": list(languages.values()),
        }
    )


def view(race_id: int, version: int, article: RaceArticle) -> RaceView:
    return RaceView(
        id=race_id,
        version=version,
        article=article,
        inherited={sub.id: resolve(article.mechanics, sub) for sub in article.subraces},
    )
