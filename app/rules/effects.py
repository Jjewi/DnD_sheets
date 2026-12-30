"""Pure, repeatable calculation of a set of grants. No storage or client state."""

from ..calculation import SPEEDS, Effect, Value


def calculate(base: dict[str, int], effects: list[Effect]) -> dict[str, Value]:
    if len({effect.key for effect in effects}) != len(effects):
        raise ValueError("Повтор источника начисления")
    results = {}
    for stat in base:
        resolve(stat, base, effects, results, ())
    return results


def resolve(stat, base, effects, results, path):
    if stat in results:
        return results[stat]
    if stat in path:
        raise ValueError("Цикл зависимостей: " + " → ".join((*path, stat)))
    value = base[stat]
    applied = []
    grants = [effect for effect in effects if stat in effect.targets]
    initial = [e for e in grants if e.op in ("SET", "EQUAL")]
    if len(initial) > 1:
        raise ValueError(f"Несколько исходных значений для {stat}")
    if initial:
        first = initial[0]
        if first.op == "EQUAL":
            linked = resolve(first.value, base, effects, results, (*path, stat))
            value = linked.effective
            applied.extend(linked.applied)
        else:
            value = first.value
        applied.append(first.key)

    # A shared slow spell inherited through EQUAL has already affected this value.
    remaining = [e for e in grants if e.key not in applied]
    low, high, forced = None, None, None
    factor, divisor, adjustment = 1, 1, 0
    for effect in remaining:
        applied.append(effect.key)
        operand = effect.value
        if effect.origin == "manual":
            adjustment += operand
        elif effect.op == "ADD":
            value += operand
        elif effect.op == "SUBTRACT":
            value -= operand
        elif effect.op == "MULTIPLY":
            factor *= operand
        elif effect.op == "DIVIDE":
            divisor *= operand
        elif effect.op == "SET_MIN":
            low = operand if low is None else max(low, operand)
        elif effect.op == "SET_MAX":
            high = operand if high is None else min(high, operand)
        elif effect.op == "OVERRIDE":
            if forced is not None:
                raise ValueError(f"Несколько принудительных значений для {stat}")
            forced = operand

    if low is not None and high is not None and low > high:
        raise ValueError(f"Несовместимые границы для {stat}")
    own = value * factor // divisor + adjustment
    effective = own
    if low is not None:
        effective = max(low, effective)
    if high is not None:
        effective = min(high, effective)
    if forced is not None:
        effective = forced
    if stat in SPEEDS:
        effective = max(0, effective)
    results[stat] = Value(own=own, effective=effective, applied=tuple(applied))
    return results[stat]
