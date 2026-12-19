"""Ordered item component fields, independent of each game's DAT joins."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import cast

from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.wiki.columns import Column, ColumnMap, positive
from PyPoE.wiki.game_id import game_id

COMMON_WEAPONS = (
    "Claw",
    "Dagger",
    "Bow",
    "Warstaff",
    "FishingRod",
    *(f"{hand} Hand {kind}" for hand in ("One", "Two") for kind in ("Sword", "Axe", "Mace")),
)

ATTRIBUTES = (
    Column("ReqStr", "required_strength", when=positive),
    Column("ReqDex", "required_dexterity", when=positive),
    Column("ReqInt", "required_intelligence", when=positive),
)
SHIELD = (Column("Block", "block"),)
CHARGES = (
    Column("MaxCharges", "charges_max"),
    Column("PerCharge", "charges_per_use"),
)


def _number(value: object) -> int | float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    msg = f"Expected a number, got {type(value).__name__}"
    raise TypeError(msg)


def _percent(value: object) -> object:
    return f"{_number(value) / 100:n}"


def _speed(value: object) -> object:
    return f"{round(1000 / _number(value), 2):n}"


def _tenths(value: object) -> object:
    return f"{_number(value) / 10:n}"


WEAPON = (
    Column("Critical", "critical_strike_chance", _percent),
    Column("Speed", "attack_speed", _speed),
    Column("DamageMin", "physical_damage_min"),
    Column("DamageMax", "physical_damage_max"),
    Column("RangeMax", "weapon_range", _tenths),
)


def defences(*, split_bounds: bool) -> ColumnMap:
    """PoE 2 fills both bounds from a single value; PoE 1 stores explicit ranges.

    Returns:
        The computed value."""
    return tuple(
        Column(source + (bound if split_bounds else ""), f"{target}_{bound.lower()}", when=positive)
        for source, target in (
            ("Armour", "armour"),
            ("Evasion", "evasion"),
            ("EnergyShield", "energy_shield"),
        )
        for bound in ("Min", "Max")
    )


def flask(buff: str) -> ColumnMap:
    return (
        Column("LifePerUse", "flask_life", when=positive),
        Column("ManaPerUse", "flask_mana", when=positive),
        Column("RecoveryTime", "flask_duration", _tenths, when=positive),
        Column(buff, "buff_id", game_id, when=bool),
    )


def currency(directions: Callable[[str], str] | None = None) -> ColumnMap:
    return (
        Column("StackSize", "stack_size"),
        Column("Description", "description", when=bool),
        Column("Directions", "help_text", directions, when=bool),
        Column("CurrencyTab_StackSize", "stack_size_currency_tab", when=positive),
    )


def _field(row: object, key: str) -> object:
    if isinstance(row, Mapping):
        return cast("Mapping[str, object]", row).get(key)
    if isinstance(row, DatRecord):
        return row[key]
    if isinstance(row, IndexResult) and len(row) == 1:
        return _field(row.only(), key)
    return None


def gem_effects(
    gems: Iterable[DatRecord], default_style: int | None, *, strict: bool = True
) -> Iterator[tuple[DatRecord, DatRecord | Mapping[str, object]]]:
    """Only the default Vaal colour has a draft. Source inspection can include all colours.

    Yields:
        The generated values.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    for gem in gems:
        raw_effects = gem["GemEffects"]
        if not isinstance(raw_effects, (list, IndexResult)):
            continue
        for effect in raw_effects:
            if not isinstance(effect, (DatRecord, Mapping)):
                if strict:
                    msg = "Unresolved gem variant or granted effect"
                    raise ValueError(msg)
                continue
            if _field(effect, "GrantedEffect") is None:
                if strict:
                    msg = "Unresolved gem variant or granted effect"
                    raise ValueError(msg)
                continue
            name = _field(effect, "Name")
            if isinstance(name, str) and "[DNT" in name:
                continue
            if (
                default_style is None
                or not gem["IsVaalVariant"]
                or _field(effect, "ItemColor") == default_style
            ):
                yield gem, effect


def gem_weights(gem: DatRecord | Mapping[str, object]) -> dict[str, int]:
    weights: dict[str, int] = {}
    for name in ("Strength", "Dexterity", "Intelligence"):
        value = _field(gem, name + "RequirementPercent")
        if type(value) is not int:
            msg = f"Expected an integer weight for {name}, got {type(value).__name__}"
            raise TypeError(msg)
        weights[name.lower()] = value
    return weights
