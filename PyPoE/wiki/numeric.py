"""Protect editor-authored values when updating numeric client fields."""

import re
from collections.abc import Mapping
from decimal import Decimal

# Several client columns use zero to suppress a field in a draft. Only a
# successful lookup of the corresponding zero can authorize that removal.
OMITTED_ZERO = frozenset(
    """required_strength required_dexterity required_intelligence
    armour_min armour_max evasion_min evasion_max energy_shield_min energy_shield_max
    movement_speed reload_time flask_life flask_mana flask_duration stack_size_currency_tab
    crafting_mod_level_min crafting_item_level_max required_level""".split()
)
ITEM_NUMBERS = OMITTED_ZERO.union(
    """size_x size_y drop_level liquid_emotion_tier physical_damage_min physical_damage_max
    critical_strike_chance attack_speed weapon_range block spirit charges_max charges_per_use
    stack_size map_tier map_area_level""".split()
)
ITEM_RANGES = ("physical_damage", "armour", "evasion", "energy_shield")


def _number(key: str, value: str) -> Decimal:
    if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError(f"Review nonstandard value for {key}")
    number = Decimal(value)
    if number < 0 and key != "movement_speed":
        raise ValueError(f"Review negative value for {key}")
    return number


def validate_range(fields: Mapping[str, str], stem: str, *, fixed: bool = False) -> None:
    low, high = stem + "_min", stem + "_max"
    if low not in fields and high not in fields:
        return
    if low not in fields or high not in fields:
        raise ValueError(f"Incomplete {stem} range")
    if stem == "random_stats" and not all(re.fullmatch(r"[0-9]+", fields[k]) for k in (low, high)):
        raise ValueError("Review nonstandard random_stats counts")
    minimum, maximum = _number(low, fields[low]), _number(high, fields[high])
    if minimum > maximum or (fixed and minimum != maximum):
        raise ValueError(f"Review {stem} range before replacing it")


def validate_item(
    before: Mapping[str, str],
    after: Mapping[str, str],
    cleared: frozenset[str] = frozenset(),
    *,
    game: int = 2,
) -> None:
    """Check only the supplied fields; guided edits include both partners of each range."""
    if not cleared <= OMITTED_ZERO or cleared.intersection(after):
        raise ValueError("Invalid or conflicting client zero evidence")
    for key in sorted(ITEM_NUMBERS.intersection(before) - after.keys() - cleared):
        if before[key]:
            raise ValueError(f"No client evidence for {key}. Review the existing value.")
    for fields in (before, after):
        for key in sorted(ITEM_NUMBERS.intersection(fields)):
            if fields is after or fields[key]:
                _number(key, fields[key])
        # PoE 1 stores independent bounds. A suppressed zero still belongs to the range.
        bounds = fields
        if game == 1 and fields is after and cleared:
            bounds = {**fields, **dict.fromkeys(cleared, "0")}
        for stem in ITEM_RANGES:
            validate_range(bounds, stem, fixed=game == 2 and stem != "physical_damage")
