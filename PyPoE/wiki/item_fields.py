"""Ordered item component fields, independent of each game's DAT joins."""

from collections.abc import Callable, Iterable, Iterator

from PyPoE.game.formats.dat import DatRecord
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
WEAPON = (
    Column("Critical", "critical_strike_chance", lambda v: f"{v / 100:n}"),
    Column("Speed", "attack_speed", lambda v: f"{round(1000 / v, 2):n}"),
    Column("DamageMin", "physical_damage_min"),
    Column("DamageMax", "physical_damage_max"),
    Column("RangeMax", "weapon_range", lambda v: f"{v / 10:n}"),
)


def defences(*, split_bounds: bool) -> ColumnMap:
    """PoE 2 fills both bounds from a single value; PoE 1 stores explicit ranges."""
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
        Column("RecoveryTime", "flask_duration", lambda v: f"{v / 10:n}", when=positive),
        Column(buff, "buff_id", game_id, when=bool),
    )


def currency(directions: Callable[[str], str] | None = None) -> ColumnMap:
    return (
        Column("StackSize", "stack_size"),
        Column("Description", "description", when=bool),
        Column("Directions", "help_text", directions, when=bool),
        Column("CurrencyTab_StackSize", "stack_size_currency_tab", when=positive),
    )


def gem_effects(
    gems: Iterable[DatRecord], default_style: int | None, *, strict: bool = True
) -> Iterator[tuple[DatRecord, DatRecord]]:
    """Only the default Vaal colour has a draft. Source inspection can include all colours."""
    for gem in gems:
        for effect in gem["GemEffects"]:
            if effect is None or effect["GrantedEffect"] is None:
                if strict:
                    msg = "Unresolved gem variant or granted effect"
                    raise ValueError(msg)
                continue
            if "[DNT" in (effect["Name"] or ""):
                continue
            if (
                default_style is None
                or not gem["IsVaalVariant"]
                or effect["ItemColor"] == default_style
            ):
                yield gem, effect


def gem_weights(gem) -> dict[str, int]:
    return {
        name.lower(): gem[name + "RequirementPercent"]
        for name in ("Strength", "Dexterity", "Intelligence")
    }
