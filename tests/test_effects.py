import pytest
from pydantic import ValidationError

from app.calculation import DEFAULTS, Build, Effect, Modifier
from app.rules.effects import calculate


def effect(key, op, value, *targets, origin="homebrew"):
    return Effect(
        key=key, op=op, value=value, targets=targets or ("strength",), source=key, origin=origin
    )


def test_defaults_and_independent_effects():
    assert calculate({}, []) == {}
    assert DEFAULTS == {
        "strength": 10,
        "dexterity": 10,
        "constitution": 10,
        "intelligence": 10,
        "wisdom": 10,
        "charisma": 10,
        "walk": 30,
        "climb": 0,
        "swim": 0,
        "fly": 0,
        "armour_class": 10,
        "initiative": 0,
    }
    base = DEFAULTS | {"strength": 14}
    grants = [
        effect("race", "ADD", 2, origin="race"),
        effect("level", "ADD", 2, origin="class"),
        effect("hb", "ADD", 3, origin="manual"),
    ]
    for op, total in [("OVERRIDE", 19), ("OVERRIDE", 0), ("SET_MIN", 21), ("SET_MAX", 19)]:
        results = calculate(
            base, [effect("gloves", op, 19 if total else 0, origin="equipment"), *grants]
        )
        score = results["strength"]
        assert score.own == 21 and score.effective == total
        assert score.applied == ("gloves", "race", "level", "hb")
        assert results["dexterity"].effective == 10
        assert results["dexterity"].applied == ()
    assert calculate(base, grants)["strength"].effective == 21
    assert base["strength"] == 14


def test_equal_tracks_chains_and_each_effect_instance_once():
    effects = [
        effect("boots", "ADD", 10, "walk"),
        effect("fins", "EQUAL", "walk", "swim"),
        effect("rope", "EQUAL", "swim", "climb"),
        effect("cold", "SUBTRACT", 10, "walk", "swim", "climb", "fly"),
        effect("other", "SUBTRACT", 10, "climb"),
    ]
    for order in [DEFAULTS, dict(reversed(DEFAULTS.items()))]:
        results = calculate(order, effects)
        assert results["walk"].effective == results["swim"].effective == 30
        assert results["climb"].effective == 20
        assert results["climb"].applied == ("boots", "cold", "fins", "rope", "other")
        assert results["fly"].own == -10
        assert results["fly"].effective == 0
    assert calculate(DEFAULTS, effects[:3])["climb"].effective == 40
    assert (
        calculate(DEFAULTS, [effect("cap", "OVERRIDE", 11, "walk"), effects[1]])["swim"].own == 11
    )


def test_arithmetic_bounds_and_rounding():
    grants = [
        effect("start", "SET", 7),
        effect("plus", "ADD", 1),
        effect("minus", "SUBTRACT", 3),
        effect("mul", "MULTIPLY", 3),
        effect("div", "DIVIDE", 4),
        effect("delta", "ADD", 5, origin="manual"),
    ]
    for order in (grants, list(reversed(grants))):
        assert calculate(DEFAULTS, order)["strength"].own == 8
    for op, values, expected in [
        ("SET_MIN", [12], 12),
        ("SET_MIN", [13, 15, 12], 15),
        ("SET_MAX", [7, 4, 9], 4),
        ("SET_MAX", [14], 10),
    ]:
        effects = [effect(str(i), op, v) for i, v in enumerate(values)]
        assert calculate(DEFAULTS, effects)["strength"].effective == expected
    fixed = [
        effect("max", "SET_MAX", 5),
        effect("min", "SET_MIN", 5),
        effect("force", "OVERRIDE", 21),
    ]
    assert calculate(DEFAULTS, fixed)["strength"].effective == 21
    assert calculate(DEFAULTS, fixed[:2])["strength"].effective == 5
    assert calculate({"strength": -11}, [effect("half", "DIVIDE", 2)])["strength"].effective == -6


@pytest.mark.parametrize(
    ("effects", "message"),
    [
        ([effect("a", "ADD", 1), effect("a", "ADD", 2)], "Повтор источника начисления"),
        (
            [effect("a", "SET", 2), effect("b", "SET", 3)],
            "Несколько исходных значений для strength",
        ),
        (
            [effect("a", "OVERRIDE", 0), effect("b", "OVERRIDE", 1)],
            "Несколько принудительных значений для strength",
        ),
        (
            [effect("a", "SET_MIN", 5), effect("b", "SET_MAX", 4)],
            "Несовместимые границы для strength",
        ),
        (
            [effect("a", "EQUAL", "swim", "walk"), effect("b", "EQUAL", "walk", "swim")],
            "Цикл зависимостей: walk → swim → walk",
        ),
    ],
)
def test_conflicts_are_explicit(effects, message):
    with pytest.raises(ValueError) as error:
        calculate(DEFAULTS, effects)
    assert str(error.value) == message


@pytest.mark.parametrize(
    ("op", "value"),
    [
        ("EQUAL", 3),
        ("ADD", "walk"),
        ("DIVIDE", 0),
        ("DIVIDE", -1),
        ("MULTIPLY", True),
        ("ADD", 2**33),
        ("RUN", 0),
    ],
)
def test_bad_operands(op, value):
    with pytest.raises(ValidationError):
        Modifier(op=op, value=value, targets=("strength",))


def test_repeated_targets_and_overflow():
    with pytest.raises(ValidationError):
        effect("a", "ADD", 3, "walk", "walk")
    with pytest.raises(ValidationError):
        calculate(DEFAULTS, [effect("a", "ADD", 2**31)])
    with pytest.raises(ValidationError):
        Build(base={"luck": 1})


def test_combine_independent_factors_before_rounding_and_sum_corrections():
    effects = [
        effect("a", "MULTIPLY", 2),
        effect("b", "MULTIPLY", 3),
        effect("c", "DIVIDE", 4),
        effect("d", "DIVIDE", 2),
        effect("e", "ADD", 2, origin="manual"),
        effect("f", "ADD", 1, origin="manual"),
    ]
    assert calculate(DEFAULTS, effects)["strength"].own == 10


def test_equipment_keeps_normal_and_attuned_properties_separate():
    from uuid import uuid4

    from app.equipment import EquipmentSource

    shield = EquipmentSource(
        name="Щит",
        instance_id=uuid4(),
        equipped=True,
        attuned=False,
        passive=(Modifier(targets=["armour_class"], op="ADD", value=2),),
        requires_attunement=(Modifier(targets=["armour_class"], op="ADD", value=1),),
    )

    def ac(item):
        return calculate(DEFAULTS, item.effects())["armour_class"].effective

    assert ac(shield) == 12
    active = shield.model_copy(update={"attuned": True})
    assert ac(active) == 13
    assert ac(active.model_copy(update={"equipped": False})) == 10
    assert active.effects()[0].key == shield.effects()[0].key
    with pytest.raises(ValidationError):
        Build(effects=active.effects())
