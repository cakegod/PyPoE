"""Check projected gem progression tables against keyed client rows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import starmap
from typing import TypedDict, cast, final

from pypoe.game.simulation.poe2_formulas import gem_stat_requirement
from pypoe.support.options import validate_options
from pypoe.wiki.poe2.gems.checks_rows import (
    add_finding,
    comma_fields,
    contiguous_levels,
    numeric,
    row_int,
    row_number,
    row_numbers,
)
from pypoe.wiki.poe2.gems.infobox import gem_table_rows
from pypoe.wiki.poe2.skill_stats import Row

_MAX_PROJECTED_LEVEL = 20


@dataclass(frozen=True, slots=True)
class _ProgressionOptions:
    primary: Mapping[int, Row]
    timing: Mapping[int, Row]
    experience: Mapping[int, Row]
    cost_types: Sequence[str]
    attributes: Mapping[str, int]
    tier: int
    support: bool
    fixed_level: int | None = None


class _ProgressionRequired(TypedDict):
    primary: Mapping[int, Row]
    timing: Mapping[int, Row]
    experience: Mapping[int, Row]
    cost_types: Sequence[str]
    attributes: Mapping[str, int]
    tier: int
    support: bool


class _ProgressionOptionKeys(_ProgressionRequired, total=False):
    fixed_level: int | None


def _progression_options(options: Mapping[str, object]) -> _ProgressionOptions:
    validate_options("check_progression", options, _ProgressionOptionKeys)
    return _ProgressionOptions(
        primary=cast("Mapping[int, Row]", options["primary"]),
        timing=cast("Mapping[int, Row]", options["timing"]),
        experience=cast("Mapping[int, Row]", options["experience"]),
        cost_types=cast("Sequence[str]", options["cost_types"]),
        attributes=cast("Mapping[str, int]", options["attributes"]),
        tier=cast("int", options["tier"]),
        support=cast("bool", options["support"]),
        fixed_level=cast("int | None", options.get("fixed_level")),
    )


@final
class _ProgressionAuditor:
    def __init__(self, options: _ProgressionOptions) -> None:
        self.options = options
        self.args: Mapping[str, str] = {}
        self.findings: list[dict[str, object]] = []
        self.table: Sequence[Sequence[str]] = []
        self.static: dict[str, str] = {}
        self.levels: dict[int, dict[str, str]] = {}
        self.expected: set[int] = set()
        self.playable: set[int] = set()
        self.mismatches: dict[str, list[dict[str, object]]] = {}
        self.mismatched_cost_shape: list[int] = []

    def run(self, args: Mapping[str, str]) -> list[dict[str, object]]:
        self.args = args
        self.findings = []
        self.mismatches = {}
        self.mismatched_cost_shape = []
        self._load_tables()
        self._check_structure()
        self._check_cost_types()
        self._check_values()
        self._emit_mismatches()
        return self.findings

    def _load_tables(self) -> None:
        self.table = gem_table_rows("gem_levels", self.args.get("gem_levels", ""))
        self.static = dict(gem_table_rows("gem_static", self.args.get("gem_static", ""))[1:])
        self.levels = {
            int(row[0]): dict(zip(self.table[0], row, strict=True)) for row in self.table[1:]
        }

    def _static_value(self, field: str) -> str | None:
        return self.static.get(field, self.args.get("static_" + field))

    def _check_fixed_level(self) -> None:
        fixed = self.options.fixed_level
        self.expected = (
            {fixed} if fixed is not None else set(contiguous_levels(self.options.primary))
        )
        marker = fixed if fixed and fixed > 1 else None
        if not numeric(self.args.get("gem_fixed_level"), marker):
            add_finding(
                self.findings,
                "error",
                "wrong_fixed_level",
                expected=marker,
                actual=self.args.get("gem_fixed_level"),
            )

    def _check_level_keys(self) -> None:
        expected_keys = sorted(self.expected)
        if [row[0] for row in self.table[1:]] != list(map(str, expected_keys)):
            add_finding(
                self.findings,
                "error",
                "wrong_level_keys",
                expected=expected_keys,
                actual=sorted(self.levels),
            )
        if gaps := sorted(
            level
            for level in self.options.primary.keys() - self.expected
            if level <= _MAX_PROJECTED_LEVEL
        ):
            add_finding(self.findings, "review", "unprojected_primary_levels", levels=gaps)
        if not self.expected and not gaps:
            add_finding(self.findings, "review", "no_primary_progression")

    def _check_display_start(self) -> None:
        opts = self.options
        self.playable = (
            self.expected
            if opts.support or opts.tier <= 1
            else {level for level in self.expected if level >= opts.tier}
        )
        floor = opts.tier if not opts.support and opts.tier > 1 and self.playable else None
        if not numeric(self.args.get("gem_min_level"), floor):
            add_finding(
                self.findings,
                "error",
                "wrong_display_start",
                expected=floor,
                actual=self.args.get("gem_min_level"),
            )

    def _check_reservation(self) -> None:
        first_timing = self.options.timing.get(1)
        if (
            self.options.support
            and first_timing is not None
            and "ReservationMultiplier" in set(first_timing.keys())
        ):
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
        opts = self.options
        if not opts.support and opts.tier > 1 and not self.playable:
            add_finding(
                self.findings, "review", "engraving_tier_outside_projection", tier=opts.tier
            )
        if not opts.support and (missing := sorted(self.playable - opts.experience.keys())):
            add_finding(self.findings, "review", "missing_playable_requirements", levels=missing)
        if missing := sorted(self.playable - opts.timing.keys()):
            add_finding(self.findings, "review", "missing_playable_effect_rows", levels=missing)

    def _check_extra_levels(self) -> None:
        opts = self.options
        if extra := sorted(
            level
            for level in opts.timing.keys() - opts.primary.keys()
            if opts.fixed_level is None
            and not opts.support
            and max(1, opts.tier) <= level <= _MAX_PROJECTED_LEVEL
        ):
            add_finding(self.findings, "review", "effect_only_playable_rows", levels=extra)

    def _check_structure(self) -> None:
        self._check_fixed_level()
        self._check_level_keys()
        self._check_display_start()
        self._check_reservation()
        self._check_playable_levels()
        self._check_extra_levels()

    def _check_cost_types(self) -> None:
        cost_types_text = comma_fields(self._static_value("cost_types") or "")
        expected_types = list(self.options.cost_types)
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
        for attribute, coefficient in self.options.attributes.items():
            self._check_value(
                attribute + "_requirement",
                level,
                gem_stat_requirement(xp_level, coefficient) if coefficient else None,
            )

    def _check_primary_row(self, level: int) -> None:
        row = self.options.primary[level]
        self._check_value(
            "damage_multiplier",
            level,
            100 + row_number(row, "BaseMultiplier") / 100,
            default="100",
        )
        columns = set(row.keys())
        if "SpellCritChance" in columns:
            spell = row_number(row, "SpellCritChance")
            attack = row_number(row, "AttackCritChance")
            if spell and attack and spell != attack:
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
        if self.options.support:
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
        if len(amounts) != len(self.options.cost_types) or any(
            amount is None for amount in amounts
        ):
            if level in self.playable:
                self.mismatched_cost_shape.append(level)
            return
        price = self.levels[level].get("cost_amounts") or self._static_value("cost_amounts") or ""
        actual = price.split(",") if price else []
        if len(actual) != len(amounts) or not all(
            starmap(numeric, zip(actual, amounts, strict=True))
        ):
            self.mismatches.setdefault("cost_amounts", []).append(
                {"level": level, "expected": amounts, "actual": price}
            )

    def _check_effect_row(self, level: int, effect: Row) -> None:
        columns = set(effect.keys())
        self._check_flat_effect(level, effect, columns)
        self._check_cost_row(level, effect)

    def _check_values(self) -> None:
        for level in sorted(self.expected & self.levels.keys()):
            xp = self.options.experience.get(level)
            if xp is not None and not self.options.support:
                self._check_requirements(level, xp)
            self._check_primary_row(level)
            effect = self.options.timing.get(level)
            if effect is not None:
                self._check_effect_row(level, effect)

    def _emit_mismatches(self) -> None:
        for field, rows in self.mismatches.items():
            add_finding(self.findings, "error", "wrong_progression_value", field=field, rows=rows)
        if self.mismatched_cost_shape:
            add_finding(
                self.findings,
                "review",
                "unresolved_cost_vector",
                levels=self.mismatched_cost_shape,
            )


def check_progression(args: Mapping[str, str], **options: object) -> list[dict[str, object]]:
    """
    Check the compact projection against the keyed DAT axes, not another export.

    Returns:
        The computed value.
    """
    return _ProgressionAuditor(_progression_options(options)).run(args)
