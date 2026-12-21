"""Check projected gem progression tables against keyed client rows."""

from typing import TYPE_CHECKING, NotRequired, TypedDict, Unpack, final

from pypoe.game.simulation.poe2_formulas import gem_stat_requirement
from pypoe.support.options import validate_options
from pypoe.wiki.poe2.gems.checks_rows import (
    add_finding,
    comma_fields,
    numeric,
    row_int,
    row_number,
    row_numbers,
)
from pypoe.wiki.poe2.gems.infobox import gem_table_rows
from pypoe.wiki.poe2.skill_stats import MAX_LEVEL, Row, level_keys, projected_count

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


class _ProgressionOptions(TypedDict):
    primary: Mapping[int, Row]
    timing: Mapping[int, Row]
    experience: Mapping[int, Row]
    cost_types: Sequence[str]
    attributes: Mapping[str, int]
    tier: int
    support: bool
    fixed_level: NotRequired[int | None]


@final
class _ProgressionAuditor:
    def __init__(self, args: Mapping[str, str], options: _ProgressionOptions) -> None:
        self.args = args
        self.primary = options["primary"]
        self.timing = options["timing"]
        self.experience = options["experience"]
        self.cost_types = options["cost_types"]
        self.attributes = options["attributes"]
        self.support = options["support"]
        self.fixed = options.get("fixed_level")
        # Only a leveling active gem has an engraving floor; fixed gems use their sole DAT key.
        self.floor = max(1, options["tier"]) if self.fixed is None and not self.support else 1
        self.available = level_keys(self.primary, fixed_level=self.fixed)
        self.expected = self.available[: projected_count(len(self.available), support=self.support)]
        self.playable = {level for level in self.expected if level >= self.floor}
        self.table = gem_table_rows("gem_levels", args.get("gem_levels", ""))
        self.static = dict(gem_table_rows("gem_static", args.get("gem_static", ""))[1:])
        self.levels = {
            int(row[0]): dict(zip(self.table[0], row, strict=True)) for row in self.table[1:]
        }
        self.findings: list[dict[str, object]] = []
        self.mismatches: dict[str, list[dict[str, object]]] = {}
        self.mismatched_cost_shape: list[int] = []

    def run(self) -> list[dict[str, object]]:
        self._check_structure()
        self._check_cost_types()
        self._check_values()
        self._emit_mismatches()
        return self.findings

    def _static_value(self, field: str) -> str | None:
        return self.static.get(field, self.args.get("static_" + field))

    def _check_fixed_level(self) -> None:
        if self.fixed is not None and not bool(self.available):
            add_finding(self.findings, "error", "missing_fixed_level", level=self.fixed)
        marker = self.fixed if (bool(self.fixed) and self.fixed > 1) else None
        if not numeric(self.args.get("gem_fixed_level"), marker):
            add_finding(
                self.findings,
                "error",
                "wrong_fixed_level",
                expected=marker,
                actual=self.args.get("gem_fixed_level"),
            )

    def _check_level_keys(self) -> None:
        if [row[0] for row in self.table[1:]] != list(map(str, self.expected)):
            add_finding(
                self.findings,
                "error",
                "wrong_level_keys",
                expected=self.expected,
                actual=sorted(self.levels),
            )
        if bool(
            gaps := sorted(
                level for level in self.primary.keys() - self.available if level <= MAX_LEVEL
            )
        ):
            add_finding(self.findings, "review", "unprojected_primary_levels", levels=gaps)
        if not bool(self.expected) and not bool(gaps):
            add_finding(self.findings, "review", "no_primary_progression")

    def _check_display_start(self) -> None:
        floor = self.floor if bool(self.floor > 1 and self.playable) else None
        if not numeric(self.args.get("gem_min_level"), floor):
            add_finding(
                self.findings,
                "error",
                "wrong_display_start",
                expected=floor,
                actual=self.args.get("gem_min_level"),
            )

    def _check_reservation(self) -> None:
        first_timing = self.timing.get(1)
        if not self.support or first_timing is None:
            return
        columns = first_timing.keys()
        if "ReservationMultiplier" in columns:
            multiplier = row_number(first_timing, "ReservationMultiplier") or 100
            if not numeric(self.args.get("reservation_multiplier", "100"), multiplier):
                add_finding(
                    self.findings,
                    "error",
                    "wrong_reservation_multiplier",
                    expected=multiplier,
                    actual=self.args.get("reservation_multiplier"),
                )

    def _check_playable_levels(self) -> None:
        if self.floor > 1 and not bool(self.playable):
            add_finding(
                self.findings, "review", "engraving_tier_outside_projection", tier=self.floor
            )
        if bool(not self.support and (missing := sorted(self.playable - self.experience.keys()))):
            add_finding(self.findings, "review", "missing_playable_requirements", levels=missing)
        if bool(missing := sorted(self.playable - self.timing.keys())):
            add_finding(self.findings, "review", "missing_playable_effect_rows", levels=missing)

        if self.fixed is None and not self.support:
            window = range(self.floor, MAX_LEVEL + 1)
            if bool(extra := [n for n in window if n in self.timing and n not in self.primary]):
                add_finding(self.findings, "review", "effect_only_playable_rows", levels=extra)

    def _check_structure(self) -> None:
        self._check_fixed_level()
        self._check_level_keys()
        self._check_display_start()
        self._check_reservation()
        self._check_playable_levels()

    def _check_cost_types(self) -> None:
        cost_types_text = comma_fields(self._static_value("cost_types") or "")
        expected_types = list(self.cost_types)
        if cost_types_text != expected_types:
            add_finding(
                self.findings,
                "error",
                "wrong_cost_types",
                expected=expected_types,
                actual=cost_types_text,
            )

    def _check_value(
        self, field: str, level: int, want: object, *, default: str | None = None
    ) -> None:
        actual = self.levels[level].get(field) or self._static_value(field) or default
        if not numeric(actual, want):
            self.mismatches.setdefault(field, []).append(
                {"level": level, "expected": want, "actual": actual}
            )

    def _check_requirements(self, level: int, xp: Row) -> None:
        xp_level = row_int(xp, "Level")
        self._check_value("level_requirement", level, xp_level)
        for attribute, coefficient in self.attributes.items():
            self._check_value(
                attribute + "_requirement",
                level,
                gem_stat_requirement(xp_level, coefficient) if bool(coefficient) else None,
            )

    def _check_primary_row(self, level: int) -> None:
        row = self.primary[level]
        self._check_value(
            "damage_multiplier",
            level,
            100 + row_number(row, "BaseMultiplier") / 100,
            default="100",
        )
        columns = row.keys()
        if "SpellCritChance" in columns:
            spell = row_number(row, "SpellCritChance")
            attack = row_number(row, "AttackCritChance")
            if bool(spell) and bool(attack) and spell != attack:
                add_finding(
                    self.findings,
                    "review",
                    "multiple_critical_chances",
                    level=level,
                    spell=spell,
                    attack=attack,
                )
            else:
                self._check_value(
                    "critical_strike_chance", level, (spell or attack) / 100, default="0"
                )

    def _check_flat_effect(self, level: int, effect: Row, columns: set[str]) -> None:
        for column, field, scale in (
            ("Cooldown", "cooldown", 1000),
            ("AttackTime", "attack_time", 1000),
            ("StoredUses", "stored_uses", 1),
            ("VaalSouls", "vaal_souls_requirement", 1),
            ("VaalStoredUses", "vaal_stored_uses", 1),
            ("SoulGainPreventionDuration", "vaal_soul_gain_prevention_time", 1000),
        ):
            if column in columns:
                self._check_value(field, level, row_number(effect, column) / scale, default="0")
        if self.support:
            self._check_value("cost_multiplier", level, row_number(effect, "CostMultiplier"))
        self._check_value(
            "attack_speed_multiplier",
            level,
            100 + row_number(effect, "AttackSpeedMultiplier"),
            default="100",
        )
        self._check_value(
            "spirit_reservation_flat", level, row_number(effect, "Reservation"), default="0"
        )

    def _check_cost_row(self, level: int, effect: Row) -> None:
        amounts = row_numbers(effect, "CostAmounts")
        if len(amounts) != len(self.cost_types) or any(amount is None for amount in amounts):
            if level in self.playable:
                self.mismatched_cost_shape.append(level)
            return
        price = self.levels[level].get("cost_amounts") or self._static_value("cost_amounts") or ""
        actual = price.split(",") if bool(price) else []
        if len(actual) != len(amounts) or not all(map(numeric, actual, amounts, strict=True)):
            self.mismatches.setdefault("cost_amounts", []).append(
                {"level": level, "expected": amounts, "actual": price}
            )

    def _check_effect_row(self, level: int, effect: Row) -> None:
        columns = set(effect.keys())
        self._check_flat_effect(level, effect, columns)
        self._check_cost_row(level, effect)

    def _check_values(self) -> None:
        for level in self.expected:
            if level not in self.levels:
                continue
            xp = self.experience.get(level)
            if xp is not None and not self.support:
                self._check_requirements(level, xp)
            self._check_primary_row(level)
            effect = self.timing.get(level)
            if effect is not None:
                self._check_effect_row(level, effect)

    def _emit_mismatches(self) -> None:
        for field, rows in self.mismatches.items():
            add_finding(self.findings, "error", "wrong_progression_value", field=field, rows=rows)
        if bool(self.mismatched_cost_shape):
            add_finding(
                self.findings,
                "review",
                "unresolved_cost_vector",
                levels=self.mismatched_cost_shape,
            )


def check_progression(
    args: Mapping[str, str], **options: Unpack[_ProgressionOptions]
) -> list[dict[str, object]]:
    """
    Check the compact projection against the keyed DAT axes, not another export.

    Returns:
        The computed value.
    """
    validate_options("check_progression", options, _ProgressionOptions)
    return _ProgressionAuditor(args, options).run()
