"""Legacy skill fields shared by the two wiki renderers."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from pypoe.wiki.columns import Column
from pypoe.wiki.game_id import game_id

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, MutableMapping


@dataclass(frozen=True, slots=True)
class SkillColumn(Column):
    """Changing values can have a different omission rule from the summary."""

    from_stats: bool = False
    static_when: Callable[..., object] | None = None
    support_only: bool = False


def _seconds(value: int) -> str:
    return f"{value / 1000:n}"


def _percent(value: int) -> str:
    return f"{value / 100:n}"


def _multiplier(value: int) -> str:
    return f"{value / 100 + 100:n}"


def _has_cost(values: list[object]) -> bool:
    return bool(values) and values[0] is not None


def _join_amounts(value: object) -> str:
    return ",".join(str(item) for item in cast("Iterable[object]", value))


def _join_cost_types(value: object) -> str:
    return ",".join(game_id(item) for item in cast("Iterable[object]", value))


def _attack_speed(value: int) -> str:
    return f"{value + 100:n}"


_number = "{:n}".format
_amounts = SkillColumn("CostAmounts", "cost_amounts", _join_amounts, _has_cost, static_when=bool)
_cost_types = SkillColumn("CostTypes", "cost_types", _join_cost_types, _has_cost, static_when=bool)
_costs = (
    SkillColumn("CostMultiplier", "cost_multiplier", _number, support_only=True),
    SkillColumn("StoredUses", "stored_uses", _number, bool),
    SkillColumn("Cooldown", "cooldown", _seconds, bool),
    SkillColumn("VaalSouls", "vaal_souls_requirement", _number, bool),
    SkillColumn("VaalStoredUses", "vaal_stored_uses", _number, bool),
    SkillColumn("SoulGainPreventionDuration", "vaal_soul_gain_prevention_time", _seconds, bool),
    SkillColumn("SpellCritChance", "critical_strike_chance", _percent, bool, from_stats=True),
    SkillColumn("AttackCritChance", "critical_strike_chance", _percent, bool, from_stats=True),
)
_damage = (
    SkillColumn("BaseMultiplier", "damage_multiplier", _multiplier, from_stats=True),
    SkillColumn("AttackSpeedMultiplier", "attack_speed_multiplier", _attack_speed),
    SkillColumn("BaseDuration", "duration", _seconds, static_when=bool),
)
_attack_time = SkillColumn("AttackTime", "attack_time", _seconds, bool)


@dataclass(frozen=True, slots=True)
class SkillColumns:
    columns: tuple[SkillColumn, ...]

    @property
    def effect_fields(self) -> tuple[str, ...]:
        return tuple(
            c.source for c in self.columns if not c.from_stats and c.source != "BaseDuration"
        )

    @property
    def stat_fields(self) -> tuple[str, ...]:
        return tuple(c.source for c in self.columns if c.from_stats)

    def write(
        self,
        output: MutableMapping[str, object],
        fields: Mapping[str, object],
        prefix: str | None = None,
        *,
        support: bool = False,
    ) -> None:
        for column in self.columns:
            value = fields.get(column.source)
            if value is None:
                continue
            if column.support_only and not support:
                continue
            condition = column.when
            if prefix is None:
                condition = column.static_when or condition
            if bool(condition is None or condition(value)):
                output[(prefix or "static_") + column.target] = (
                    column.format(value) if bool(column.format) else value
                )


POE1_FIELDS = SkillColumns(
    (
        _amounts,
        _cost_types,
        *_costs,
        SkillColumn("DamageEffectiveness", "damage_effectiveness", _multiplier, from_stats=True),
        *_damage,
        SkillColumn("ManaReservationFlat", "mana_reservation_flat", _number, bool),
        SkillColumn("ManaReservationPercent", "mana_reservation_percent", _percent, bool),
        SkillColumn("LifeReservationFlat", "life_reservation_flat", _number, bool),
        SkillColumn("LifeReservationPercent", "life_reservation_percent", _percent, bool),
        _attack_time,
    )
)
POE2_FIELDS = SkillColumns(
    (
        _amounts,
        *_costs,
        *_damage,
        SkillColumn("Reservation", "spirit_reservation_flat", _number, bool),
        _attack_time,
    )
)
