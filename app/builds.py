"""Translate pinned library choices and player edits to reproducible effect lists."""

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from . import models, schemas
from .calculation import (
    ABILITIES,
    COLUMNS,
    DEFAULTS,
    SPEEDS,
    Ancestry,
    Build,
    Calculation,
    Effect,
    RaceChoice,
)
from .library import load_race
from .races import resolve
from .rule_profiles import RuleProfile
from .rules.availability import can_choose
from .rules.effects import calculate


class BuildError(ValueError):
    """A safe message for the sheet editor."""


async def race_effects(db: AsyncSession, profile: RuleProfile, player_id: int, race: RaceChoice):
    record = await load_race(
        db, owner_id=player_id, race_id=race.id, version=race.version, subrace_id=race.subrace
    )
    if not record or not can_choose(profile, record[0], player_id=player_id):
        raise BuildError("Раса, версия или подвид недоступны")
    ref, article, sub = record
    chosen = sub or article
    mechanics = resolve(article.mechanics, sub) if sub else article.mechanics
    ancestry = Ancestry(
        ref=ref,
        name=chosen.name,
        source=chosen.source,
        size=mechanics.size,
        traits=chosen.traits or article.traits,
        languages=mechanics.languages,
    )
    effects = []
    parent_ref = ref.model_copy(update={"category": "race", "variant_id": None})
    speeds = {key: getattr(mechanics, key) for key in SPEEDS}
    for key, value in (mechanics.bonuses | speeds).items():
        if value is None:
            continue
        if key in SPEEDS:
            inherited = sub is None or getattr(sub.mechanics, key) is None
            op = "EQUAL" if isinstance(value, str) else "SET"
        else:
            inherited = sub is None or key not in sub.mechanics.bonuses
            op = "ADD"
        owner = article if inherited else sub
        effects.append(
            Effect(
                key=f"race:{key}",
                origin="race" if inherited else "subrace",
                source=owner.name,
                article_source=owner.source,
                reference=parent_ref if inherited else ref,
                targets=(key,),
                op=op,
                value=value,
            )
        )
    return ancestry, effects


def evaluate(
    build: Build, ancestry: Ancestry | None, grants: list[Effect], edits: dict
) -> Calculation:
    base = DEFAULTS | build.base
    manual = {k: v for k, v in build.manual.items() if v}
    active = grants + [
        Effect(
            key=f"homebrew:{e.id}",
            origin="homebrew",
            source=e.name,
            targets=e.targets,
            op=e.op,
            value=e.value,
        )
        for e in build.effects
        if e.enabled
    ]

    def run():
        effects = active + [
            Effect(
                key=f"manual:{key}",
                origin="manual",
                source="Homebrew",
                targets=(key,),
                op="ADD",
                value=amount,
            )
            for key, amount in manual.items()
        ]
        return effects, calculate(base, effects)

    effects, results = run()
    # A dependent stat always has at least one more applied key than its parent.
    # Resolve simultaneous edits in that order, independent of JSON key order.
    for key in sorted(edits, key=lambda k: len(results[k].applied)):
        value = results[key]
        if edits[key] == value.effective:
            continue
        if not value.applied:
            base[key] = edits[key]
        else:
            delta = manual.get(key, 0) + edits[key] - value.own
            if delta:
                manual[key] = delta
            else:
                manual.pop(key, None)
        effects, results = run()

    canonical = Build(base=base, manual=manual, race=build.race, effects=build.effects)
    return Calculation(build=canonical, ancestry=ancestry, effects=effects, values=results)


async def compute(
    db: AsyncSession, player_id: int, build: Build, edits: dict | None = None
) -> Calculation:
    profile = RuleProfile(owner_id=player_id, edition="5e14")
    try:
        ancestry, grants = None, []
        if build.race:
            ancestry, grants = await race_effects(db, profile, player_id, build.race)
        return evaluate(build, ancestry, grants, edits or {})
    except ValidationError as exc:
        raise BuildError("Результат расчёта выходит за допустимые границы") from exc
    except ValueError as exc:
        raise BuildError(str(exc)) from exc


async def restore_legacy(db: AsyncSession, sheet: models.Character) -> schemas.Character:
    """Preview conversion of a pre-engine snapshot. Never write from a GET."""
    response = schemas.Character.model_validate(sheet, from_attributes=True)
    old = sheet.details.get("library_race")
    if sheet.calculation or old is None:
        return response
    try:
        choice = RaceChoice(id=old["id"], version=old["version"], subrace=old.get("subrace"))
        base = {key: old["applied"][key]["base"] for key in ABILITIES}
        base.update(
            walk=old["baseSpeed"], armour_class=sheet.armour_class, initiative=sheet.initiative
        )
        totals = {key: getattr(sheet, column) for key, column in COLUMNS.items()}
        result = await compute(db, sheet.owner_id, Build(base=base, race=choice), totals)
        if any(result.values[k].effective != v for k, v in totals.items()):
            raise BuildError("Несовместимые итоги")
        response.calculation = result
    except (ValueError, KeyError, TypeError, AttributeError):
        response.calculation_warning = "Старая ссылка на расу недоступна. Итоги сохранены как основа. Проверьте их перед выбором расы."
    return response
