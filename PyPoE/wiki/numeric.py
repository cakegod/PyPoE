"""Parse the numeric part of an Item edit, including evidence for omitted zeros."""

import re
from collections.abc import Mapping
from decimal import Decimal

POE2_GAME = 2

# Several client columns use zero to suppress a field in a draft. Only a
# successful lookup of the corresponding zero can authorize that removal.
OMITTED_ZERO = frozenset(
    [
        "required_strength",
        "required_dexterity",
        "required_intelligence",
        "armour_min",
        "armour_max",
        "evasion_min",
        "evasion_max",
        "energy_shield_min",
        "energy_shield_max",
        "movement_speed",
        "reload_time",
        "flask_life",
        "flask_mana",
        "flask_duration",
        "stack_size_currency_tab",
        "crafting_mod_level_min",
        "crafting_item_level_max",
        "required_level",
        "ward_min",
        "ward_max",
    ]
)
ITEM_NUMBERS = OMITTED_ZERO.union(
    [
        "size_x",
        "size_y",
        "drop_level",
        "liquid_emotion_tier",
        "physical_damage_min",
        "physical_damage_max",
        "critical_strike_chance",
        "attack_speed",
        "weapon_range",
        "block",
        "spirit",
        "charges_max",
        "charges_per_use",
        "stack_size",
        "map_tier",
        "map_area_level",
        "blight_item_tier",
        "essence_level",
        "essence_level_restriction",
        "essence_type",
        "heist_required_job_level",
        "heist_target_value_multi",
        "map_fragment_limit",
        "sentinel_charge",
        "sentinel_duration",
        "sentinel_empowerment",
        "sentinel_empowers",
        "tattoo_max_adjacent",
        "tattoo_min_adjacent",
        "tattoo_tribe",
        "tincture_cooldown",
        "tincture_mana_burn",
    ]
)
ITEM_RANGES = ("physical_damage", "armour", "evasion", "energy_shield", "ward")
_FRACTIONAL = frozenset(
    [
        "movement_speed",
        "attack_speed",
        "critical_strike_chance",
        "weapon_range",
        "flask_duration",
        "reload_time",
        "heist_target_value_multi",
        "tincture_cooldown",
        "tincture_mana_burn",
    ]
)


def _number(key: str, value: object) -> Decimal:
    if not isinstance(value, str | int | float) or not re.fullmatch(
        r"-?[0-9]+(?:\.[0-9]+)?", str(value)
    ):
        msg = f"Review nonstandard value for {key}"
        raise ValueError(msg)
    number = Decimal(str(value))
    if number < 0 and key != "movement_speed" and not key.startswith("buff_value"):
        msg = f"Review negative value for {key}"
        raise ValueError(msg)
    if key not in _FRACTIONAL and number != number.to_integral_value():
        msg = f"Review fractional value for {key}"
        raise ValueError(msg)
    return number


def random_stats(fields: Mapping[str, object]) -> tuple[int, int] | None:
    low, high = "random_stats_min", "random_stats_max"
    if low not in fields and high not in fields:
        return None
    if low not in fields or high not in fields:
        msg = "Incomplete random_stats range"
        raise ValueError(msg)
    if not all(re.fullmatch(r"[0-9]+", str(fields[k])) for k in (low, high)):
        msg = "Review nonstandard random_stats counts"
        raise ValueError(msg)
    minimum, maximum = int(str(fields[low])), int(str(fields[high]))
    if minimum > maximum:
        msg = "Review random_stats range before replacing it"
        raise ValueError(msg)
    return minimum, maximum


def _numbers(fields: Mapping[str, object], *, existing: bool) -> dict[str, Decimal]:
    keys = fields.keys() & ITEM_NUMBERS
    keys.update(
        k for k in fields if k.startswith("buff_value") and re.fullmatch(r"buff_value[1-9]\d*", k)
    )
    return {
        k: _number(k, fields[k])
        for k in sorted(keys)
        if not existing
        or (not isinstance(fields[k], str) or bool(fields[k]))
        or k.rpartition("_")[0] in ITEM_RANGES
    }


def item_update(
    before: Mapping[str, str],
    after: Mapping[str, object],
    cleared: frozenset[str] | None = None,
    *,
    game: int = 2,
) -> dict[str, Decimal]:
    """Return all numeric replacements, including proven zeros absent from the draft.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if cleared is None:
        cleared = frozenset()
    if not cleared <= OMITTED_ZERO or cleared.intersection(after):
        msg = "Invalid or conflicting client zero evidence"
        raise ValueError(msg)
    current = _numbers(before, existing=True)
    desired = _numbers(after, existing=False)
    desired.update(dict.fromkeys(cleared, Decimal(0)))
    if missing := current.keys() - desired.keys():
        msg = f"No client evidence for {min(missing)}. Review the existing value."
        raise ValueError(msg)

    for stem in ITEM_RANGES:
        low, high = stem + "_min", stem + "_max"
        # PoE 1 can suppress a zero minimum and retain a positive maximum.
        # The same export must be able to read its own abbreviated range.
        if game == 1 and low in cleared and low not in before and high in current:
            current[low] = desired[low]
        for values in (current, desired):
            if low not in values and high not in values:
                continue
            if low not in values or high not in values:
                msg = f"Incomplete {stem} range"
                raise ValueError(msg)
            fixed = game == POE2_GAME and stem != "physical_damage"
            repair = (
                values is current
                and fixed
                and low not in cleared
                and high not in cleared
                and low in desired
                and high in desired
                and desired[low] == desired[high]
                and (values[low] == desired[low] or values[high] == desired[high])
            )
            if values[low] > values[high] or (fixed and values[low] != values[high] and not repair):
                msg = f"Review {stem} range before replacing it"
                raise ValueError(msg)
    return desired
