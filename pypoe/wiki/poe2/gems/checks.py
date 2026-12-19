"""Check rendered fields against the original client rows, not display names."""

import math
import re
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import starmap, takewhile
from typing import Protocol, TypeGuard, cast, final

from pypoe.export.context import DataContext, use_data_context
from pypoe.game.formats.dat import DatRecord, IndexKey, IndexMap, IndexResult, RelationalReader
from pypoe.game.simulation.poe2_formulas import gem_stat_requirement
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.gems.comparison import SECTION_TEXT, normalized_field
from pypoe.wiki.poe2.gems.infobox import gem_table_rows
from pypoe.wiki.poe2.minion_commands import command_target, is_command
from pypoe.wiki.poe2.parser import process_keywords
from pypoe.wiki.poe2.skill_stats import Row, SkillLevels, hidden_stat_set
from pypoe.wiki.poe2.skills import SectionEvidence
from pypoe.wiki.skill_progression import StatValues

_MAX_PROJECTED_LEVEL = 20
_FULL_TRIGGER_CHANCE = 100


class _CheckSource(Protocol):
    rr: RelationalReader
    data_context: DataContext

    def index_for(self, table_name: str, column: str) -> IndexMap: ...
    def projectile_speed(self, effect: Row) -> str | None: ...


_LABELS = {
    "fewer_sections_than_stat_owners": "Fewer visible sections than stat sets",
    "no_description": "Missing description",
    "repeated_section_lines": "Repeated lines across sections",
    "engraving_tier_outside_projection": "No playable level for this engraving tier",
    "unlocalized_tooltip": "Tooltip contains untranslated text",
}


def finding_label(check: str) -> str:
    return _LABELS.get(check, check.replace("_", " ").capitalize())


def _canonical(value: str, key: str) -> object:
    field = normalized_field(key, value)
    return sorted(field) if key == "gem_stats" else field


def missing_fields(data: Mapping[str, object], arguments: Mapping[str, str]) -> list[str]:
    """
    Check the actual wikitext survived formatting, including delimiters and wiki links.

    Returns:
        The computed value.
    """
    expected = {
        key: _canonical(str(value), key) for key, value in data.items() if value is not None
    }
    found = {key: _canonical(value, key) for key, value in arguments.items()}
    return sorted(
        key for key in expected.keys() | found.keys() if expected.get(key) != found.get(key)
    )


def _numeric(value: str | None, expected: object) -> bool:
    if value is None or expected is None:
        return value is expected
    try:
        number = float(value)
        if isinstance(expected, int):
            return number == expected
        return math.isclose(number, float(str(expected)), abs_tol=1e-8, rel_tol=1e-6)
    except ValueError:
        return False


def _contiguous_levels(primary: Mapping[int, Row], fixed_level: int | None = None) -> Iterator[int]:
    levels = range(1, 21) if fixed_level is None else (fixed_level,)
    return takewhile(primary.__contains__, levels)


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _get(row: Row, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    return row.get(key)


def _raw_list(row: Row, key: str) -> list[object]:
    value = _get(row, key)
    if not isinstance(value, list):
        return []
    return list(cast("list[object]", value))


def _number(row: Row, key: str, default: float = 0) -> int | float:
    value = _get(row, key)
    if isinstance(value, (int, float)):
        return value
    if value is None:
        return default
    raise TypeError(f"Expected number in {key!r}, got {type(value).__name__}")


def _numbers(row: Row, key: str) -> list[int | float | None]:
    value = _get(row, key)
    if not isinstance(value, list):
        return []
    result: list[int | float | None] = []
    for item in cast("list[object]", value):
        if isinstance(item, (int, float)):
            result.append(item)
        elif item is None:
            result.append(None)
        else:
            msg = f"Expected numeric list in {key!r}, got {type(item).__name__}"
            raise TypeError(msg)
    return result


def _records(row: Row, key: str) -> list[Row]:
    value = _get(row, key)
    if isinstance(value, DatRecord) or _is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(cast("list[Row]", value))
    if isinstance(value, list):
        return [
            item
            for item in cast("list[object]", value)
            if isinstance(item, DatRecord) or _is_mapping(item)
        ]
    return []


def _dat_records(row: Row, key: str) -> list[DatRecord]:
    return [item for item in _records(row, key) if isinstance(item, DatRecord)]


def _record(row: Row, key: str) -> DatRecord | None:
    value = _get(row, key)
    if isinstance(value, DatRecord):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    return None


def _record_like(row: Row, key: str) -> Row | None:
    value = _get(row, key)
    if isinstance(value, IndexResult):
        return value.only() if len(value) == 1 else None
    if isinstance(value, DatRecord) or _is_mapping(value):
        return value
    return None


def _ids(row: Row, key: str) -> list[str]:
    return [str(game_id(item)) for item in _records(row, key)]


def _flag(row: Row, key: str) -> bool:
    value = _get(row, key)
    return value if isinstance(value, bool) else False


def _int(row: Row, key: str, default: int = 0) -> int:
    value = _get(row, key)
    if type(value) is int:
        return value
    if value is None:
        return default
    raise TypeError(f"Expected integer in {key!r}, got {type(value).__name__}")


def _text(row: Row | None, key: str, default: str = "") -> str:
    if row is None:
        return default
    value = _get(row, key)
    if isinstance(value, str):
        return value
    if value is None:
        return default
    raise TypeError(f"Expected text in {key!r}, got {type(value).__name__}")


def _comma_fields(value: str) -> list[str]:
    return [field for part in value.split(",") if (field := part.strip())]


def _add_finding(
    findings: list[dict[str, object]], severity: str, check: str, **detail: object
) -> None:
    findings.append({"severity": severity, "check": check, **detail})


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


_PROGRESSION_KEYS = frozenset(
    {
        "primary",
        "timing",
        "experience",
        "cost_types",
        "attributes",
        "tier",
        "support",
        "fixed_level",
    }
)


def _required_option(options: Mapping[str, object], key: str) -> object:
    if key not in options:
        raise TypeError(f"check_progression() missing required keyword-only argument: {key!r}")
    return options[key]


def _progression_options(options: Mapping[str, object]) -> _ProgressionOptions:
    if unknown := sorted(options.keys() - _PROGRESSION_KEYS):
        raise TypeError(f"check_progression() got an unexpected keyword argument {unknown[0]!r}")
    return _ProgressionOptions(
        primary=cast("Mapping[int, Row]", _required_option(options, "primary")),
        timing=cast("Mapping[int, Row]", _required_option(options, "timing")),
        experience=cast("Mapping[int, Row]", _required_option(options, "experience")),
        cost_types=cast("Sequence[str]", _required_option(options, "cost_types")),
        attributes=cast("Mapping[str, int]", _required_option(options, "attributes")),
        tier=cast("int", _required_option(options, "tier")),
        support=cast("bool", _required_option(options, "support")),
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
            {fixed} if fixed is not None else set(_contiguous_levels(self.options.primary))
        )
        marker = fixed if fixed and fixed > 1 else None
        if not _numeric(self.args.get("gem_fixed_level"), marker):
            _add_finding(
                self.findings,
                "error",
                "wrong_fixed_level",
                expected=marker,
                actual=self.args.get("gem_fixed_level"),
            )

    def _check_level_keys(self) -> None:
        expected_keys = sorted(self.expected)
        if [row[0] for row in self.table[1:]] != list(map(str, expected_keys)):
            _add_finding(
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
            _add_finding(self.findings, "review", "unprojected_primary_levels", levels=gaps)
        if not self.expected and not gaps:
            _add_finding(self.findings, "review", "no_primary_progression")

    def _check_display_start(self) -> None:
        opts = self.options
        self.playable = (
            self.expected
            if opts.support or opts.tier <= 1
            else {level for level in self.expected if level >= opts.tier}
        )
        floor = opts.tier if not opts.support and opts.tier > 1 and self.playable else None
        if not _numeric(self.args.get("gem_min_level"), floor):
            _add_finding(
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
            multiplier = _number(first_timing, "ReservationMultiplier") or 100
            if not _numeric(self.args.get("reservation_multiplier", "100"), multiplier):
                _add_finding(
                    self.findings,
                    "error",
                    "wrong_reservation_multiplier",
                    expected=multiplier,
                    actual=self.args.get("reservation_multiplier"),
                )

    def _check_playable_levels(self) -> None:
        opts = self.options
        if not opts.support and opts.tier > 1 and not self.playable:
            _add_finding(
                self.findings, "review", "engraving_tier_outside_projection", tier=opts.tier
            )
        if not opts.support and (missing := sorted(self.playable - opts.experience.keys())):
            _add_finding(self.findings, "review", "missing_playable_requirements", levels=missing)
        if missing := sorted(self.playable - opts.timing.keys()):
            _add_finding(self.findings, "review", "missing_playable_effect_rows", levels=missing)

    def _check_extra_levels(self) -> None:
        opts = self.options
        if extra := sorted(
            level
            for level in opts.timing.keys() - opts.primary.keys()
            if opts.fixed_level is None
            and not opts.support
            and max(1, opts.tier) <= level <= _MAX_PROJECTED_LEVEL
        ):
            _add_finding(self.findings, "review", "effect_only_playable_rows", levels=extra)

    def _check_structure(self) -> None:
        self._check_fixed_level()
        self._check_level_keys()
        self._check_display_start()
        self._check_reservation()
        self._check_playable_levels()
        self._check_extra_levels()

    def _check_cost_types(self) -> None:
        cost_types_text = _comma_fields(self._static_value("cost_types") or "")
        expected_types = list(self.options.cost_types)
        if cost_types_text != expected_types:
            _add_finding(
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
        if not _numeric(actual, want):
            self.mismatches.setdefault(field, []).append(
                {"level": level, "expected": want, "actual": actual}
            )

    def _check_requirements(self, level: int, xp: Row) -> None:
        xp_level = _int(xp, "Level")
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
            "damage_multiplier", level, 100 + _number(row, "BaseMultiplier") / 100, default="100"
        )
        columns = set(row.keys())
        if "SpellCritChance" in columns:
            spell = _number(row, "SpellCritChance")
            attack = _number(row, "AttackCritChance")
            if spell and attack and spell != attack:
                _add_finding(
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
                self._check_value(field, level, _number(effect, column) / scale, default="0")
        if self.options.support:
            self._check_value("cost_multiplier", level, _number(effect, "CostMultiplier"))
        self._check_value(
            "attack_speed_multiplier",
            level,
            100 + _number(effect, "AttackSpeedMultiplier"),
            default="100",
        )
        self._check_value(
            "spirit_reservation_flat", level, _number(effect, "Reservation"), default="0"
        )

    def _check_cost_row(self, level: int, effect: Row) -> None:
        amounts = _numbers(effect, "CostAmounts")
        if len(amounts) != len(self.options.cost_types) or any(
            amount is None for amount in amounts
        ):
            if level in self.playable:
                self.mismatched_cost_shape.append(level)
            return
        price = self.levels[level].get("cost_amounts") or self._static_value("cost_amounts") or ""
        actual = price.split(",") if price else []
        if len(actual) != len(amounts) or not all(
            starmap(_numeric, zip(actual, amounts, strict=True))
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
            _add_finding(self.findings, "error", "wrong_progression_value", field=field, rows=rows)
        if self.mismatched_cost_shape:
            _add_finding(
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


@final
class _StatChecker:
    def __init__(
        self,
        args: Mapping[str, str],
        owner: Row | None,
        primary: Mapping[int, Row],
        quality: Sequence[Row],
        fixed_level: int | None = None,
    ) -> None:
        self.args = args
        self.owner = owner
        self.primary = primary
        self.quality = quality
        self.fixed_level = fixed_level
        self.findings: list[dict[str, object]] = []

    def run(self) -> list[dict[str, object]]:
        self.findings = []
        stats = self._read("gem_stats")
        static = stats.pop(0, {})
        if self.owner is not None:
            self._check_owner(self.owner, static, stats)
        if stats or (static and (self.fixed_level or 1) not in self.primary):
            _add_finding(
                self.findings,
                "error",
                "stats_outside_projection",
                levels=sorted(stats),
                static=bool(static),
            )
        self._check_quality()
        return self.findings

    def _read(self, table: str) -> dict[int, dict[str, str]]:
        groups: dict[int, dict[str, str]] = {}
        for group, slot, stat, amount in gem_table_rows(table, self.args.get(table, ""))[1:]:
            values = groups.setdefault(int(group), {})
            if stat in values:
                _add_finding(
                    self.findings,
                    "error",
                    "duplicate_stat",
                    table=table,
                    group=group,
                    stat=stat,
                )
            if int(slot) != len(values) + 1:
                _add_finding(
                    self.findings,
                    "error",
                    "wrong_stat_slot",
                    table=table,
                    group=group,
                    slot=slot,
                )
            values[stat] = amount
        return groups

    def _compare(
        self,
        table: str,
        group: int,
        expected: Mapping[str, object],
        actual: Mapping[str, str],
    ) -> None:
        for stat in sorted(expected.keys() | actual.keys()):
            # The wiki projection omits zero contributions, but a reported zero
            # still needs a matching source stat. Never default an unknown ID to 0.
            want = expected.get(stat)
            if want == 0 and stat not in actual:
                continue
            found = actual.get(stat)
            if not _numeric(found, want):
                _add_finding(
                    self.findings,
                    "error",
                    "wrong_stat_value",
                    table=table,
                    group=group,
                    stat=stat,
                    expected=want,
                    actual=found,
                )

    def _validate_pairs(self, row: Row, ids: str, amounts: str) -> None:
        for _entry in self._pairs(row, ids, amounts):
            continue

    def _pairs(self, row: Row, ids: str, amounts: str) -> Iterator[tuple[object, object]]:
        raw_stats = _raw_list(row, ids)
        raw_values = _raw_list(row, amounts)
        if len(raw_stats) != len(raw_values) or None in raw_stats or None in raw_values:
            self.findings.append(
                {
                    "severity": "review",
                    "check": "unresolved_stat_vector",
                    "field": ids,
                    "stats": len(raw_stats),
                    "values": len(raw_values),
                }
            )
        return iter(zip(raw_stats, raw_values, strict=False))

    def _check_owner(
        self, owner: Row, static: dict[str, str], stats: dict[int, dict[str, str]]
    ) -> None:
        implicit = Counter(game_id(stat) for stat in _records(owner, "ImplicitStats"))
        if duplicates := sorted(stat for stat, count in implicit.items() if count > 1):
            self.findings.append(
                {"severity": "review", "check": "repeated_implicit_flags", "stats": duplicates}
            )
        self._validate_pairs(owner, "ConstantStats", "ConstantStatsValues")
        base = StatValues.from_set(owner)
        for level in _contiguous_levels(self.primary, self.fixed_level):
            row = self.primary[level]
            self._validate_pairs(row, "FloatStats", "BaseResolvedValues")
            self._validate_pairs(row, "AdditionalStats", "AdditionalStatsValues")
            dynamic = stats.pop(level, {})
            for stat in sorted(static.keys() & dynamic.keys()):
                _add_finding(
                    self.findings,
                    "error",
                    "duplicate_stat",
                    table="gem_stats",
                    group=level,
                    stat=stat,
                )
            self._compare("gem_stats", level, base.at_level(row).values, static | dynamic)

    def _check_quality(self) -> None:
        # Only the standard quality vector belongs in the numeric wiki group.
        # Alternate stats have their own targets and may contribute tooltip text.
        bonuses: dict[str, int] = {}
        for row in self.quality:
            self._validate_pairs(row, "AltStats", "AltStatValuesPermille")
            for stat, value in self._pairs(row, "Stats", "StatsValuesPermille"):
                if stat is not None and isinstance(value, int):
                    key = game_id(stat)
                    if key in bonuses:
                        _add_finding(self.findings, "error", "ambiguous_quality_stat", stat=key)
                    bonuses[key] = value
        exported = self._read("gem_quality_stats")
        self._compare("gem_quality_stats", 1, bonuses, exported.pop(1, {}))
        if exported:
            _add_finding(
                self.findings, "error", "unexpected_quality_groups", groups=sorted(exported)
            )


def check_stats(
    args: Mapping[str, str],
    owner: Row | None,
    primary: Mapping[int, Row],
    quality: Sequence[Row],
    *,
    fixed_level: int | None = None,
) -> list[dict[str, object]]:
    """
    Check both directions, including omitted stats and level-zero (static) values.

    Returns:
        The computed value.
    """
    return _StatChecker(args, owner, primary, quality, fixed_level).run()


def internal_reason(variant: Row) -> str | None:
    """
    Keep placeholders inspectable without proposing them as public wiki pages.

    Returns:
        The computed value.
    """
    granted = _record_like(variant, "GrantedEffect")
    if granted is None:
        return None
    effect = game_id(granted)
    if effect == "DoLiterallyNothingPlayer":
        return "Placeholder effect"
    if effect == "UnusablePlayer":
        return "Removed skill"
    if effect in {"PlaytestAttack", "PlaytestSlam", "PlaytestSpell"}:
        return "Playtest skill"
    active = _record_like(granted, "ActiveSkill")
    description = (
        _text(active, "Description") if active is not None else _text(variant, "SupportText")
    )
    if description.startswith(("[DNT", "[UNUSED")):
        return "Primary description marked internal by the client"
    return None


def check_description(arguments: Mapping[str, str], description: str) -> list[dict[str, object]]:
    """
    Some gems describe their entire effect through translated stat lines.

    Returns:
        The computed value.
    """
    actual = arguments.get("gem_description", "").strip().replace("{{!}}", "|")
    expected = process_keywords(description or "").strip()
    if expected != actual:
        return [
            {
                "severity": "error",
                "check": "wrong_description",
                "expected": expected,
                "actual": actual,
            }
        ]
    if not expected and not any(
        SECTION_TEXT.fullmatch(key) and text.strip() for key, text in arguments.items()
    ):
        return [{"severity": "review", "check": "no_description"}]
    return []


def _control_only(owner: Row, rows: Sequence[Row], *, primary: bool) -> bool:
    """
    Untranslated trigger, targeting and movement controls do not make a tooltip.

    Returns:
        The computed value.
    """
    if not rows or any(_get(row, "FloatStats") or _get(row, "AdditionalStats") for row in rows):
        return False
    for stat in _raw_list(owner, "ImplicitStats"):
        # A new public flag without a translation still needs an editor.
        if stat is None or not (isinstance(stat, DatRecord) or _is_mapping(stat)):
            return False
        if _get(stat, "IsPublic") and game_id(stat) not in {
            "disable_all_skill_indicators",
            "ignore_talisman_inherent_form_restriction",
            "projectile_uses_contact_direction",
            "projectile_uses_contact_position",
            "skill_unusable",
        }:
            return False
    controls = {
        "skill_disabled_unless_cloned",
        "skill_desired_amount_override",
        "movement_speed_+%_final_while_performing_action",
        "movement_speed_acceleration_+%_per_second_while_performing_action",
        "movement_speed_while_performing_action_locked_duration_%",
    }
    for stat, amount in zip(
        _raw_list(owner, "ConstantStats"), _raw_list(owner, "ConstantStatsValues"), strict=True
    ):
        if stat is None or not (isinstance(stat, DatRecord) or _is_mapping(stat)):
            return False
        key = game_id(stat)
        # The primary spear's reach is stored and independently checked in
        # gem_stats. It is not a second damage/radius line for the explosion.
        if primary and key == "main_hand_weapon_range_+" and not _get(stat, "IsPublic"):
            continue
        if (
            key == "support_%_chance_to_trigger_forward_sword_on_attack_hit"
            and amount == _FULL_TRIGGER_CHANCE
        ):
            continue
        if key not in controls:
            return False
    return True


def _level_rows(value: object) -> Sequence[Row]:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(cast("list[Row]", value))
    if isinstance(value, list):
        return [
            item
            for item in cast("list[object]", value)
            if isinstance(item, DatRecord) or _is_mapping(item)
        ]
    return []


def _section_findings(
    arguments: Mapping[str, str],
    owners: Mapping[str, Row],
    levels: Mapping[IndexKey, IndexResult],
    source_text: Mapping[str, str],
    *,
    primary: Row | None,
) -> Iterator[dict[str, object]]:
    """
    Check the final wikitext against each stat set before grouping and display order.

    Yields:
        The computed values.
    """

    def body(value: str) -> str:
        return "\n".join(line.strip() for line in value.replace("<br>", "\n").splitlines()).strip()

    sections = [
        (arguments.get(key.removesuffix("text") + "name", "").strip(), body(text))
        for key, text in arguments.items()
        if SECTION_TEXT.fullmatch(key)
    ]
    counts = Counter(line for _, text in sections for line in set(text.splitlines()) if line)
    repeated = {line for line, count in counts.items() if count > 1}
    if repeated:
        # A projectile and its explosion can share conversion or damage. Require
        # distinct named hits and a complete independently translated block for each.
        shared = [
            (name, text) for name, text in sections if repeated.intersection(text.splitlines())
        ]
        names = {name.casefold() for name, _ in shared if name}
        texts = {text for _, text in shared}
        if not (
            len(names) == len(texts) == len(shared)
            and texts.issubset(body(text) for text in source_text.values())
        ):
            yield {
                "severity": "review",
                "check": "repeated_section_lines",
                "lines": sorted(repeated),
            }
    if len(owners) > 1 and len(sections) < len(owners):
        # Unnamed effects can be joined in one block. Display order can also
        # coalesce identical summons. Match whole lines, never partial numbers.
        blocks = [f"\n{text}\n" for _, text in sections]
        unexplained: list[str] = []
        for key, owner in owners.items():
            if key in source_text:
                translated = body(source_text[key])
                if translated and any(f"\n{translated}\n" in block for block in blocks):
                    continue
                if not translated and _control_only(
                    owner,
                    _level_rows(levels.get(cast("IndexKey", owner))),
                    primary=owner == primary,
                ):
                    continue
            unexplained.append(key)
        if unexplained:
            yield {
                "severity": "review",
                "check": "fewer_sections_than_stat_owners",
                "owners": sorted(owners),
                "unaccounted_owners": sorted(unexplained),
                "sections": len(sections),
            }


@final
class _VariantAudit:
    def __init__(
        self,
        source: _CheckSource,
        arguments: Mapping[str, str],
        gem: Row,
        variant: Row,
        evidence: SectionEvidence | None,
    ) -> None:
        self.source = source
        self.arguments = arguments
        self.gem = gem
        self.variant = variant
        self.evidence = evidence
        effect = _record(variant, "GrantedEffect")
        if effect is None:
            raise TypeError("Gem variant has no GrantedEffect")
        self.effect: DatRecord = effect
        self.owner: Row | None = _record(effect, "StatSet")
        self.levels: SkillLevels = SkillLevels(source.index_for, effect, gem)
        self.support: bool = _flag(effect, "IsSupport")
        self.additional: list[DatRecord] = _dat_records(variant, "AdditionalGrantedEffects")
        self.quality: list[Row] = []

    def run(self) -> list[dict[str, object]]:
        findings = self._progression_findings()
        findings.extend(self._link_findings())
        findings.extend(self._property_findings())
        self._description_findings(findings)
        findings.extend(self._quality_findings())
        self._owner_section_findings(findings)
        findings.extend(self._evidence_findings())
        findings.extend(self._stat_findings())
        return findings

    def _progression_findings(self) -> list[dict[str, object]]:
        findings = check_progression(
            self.arguments,
            fixed_level=self.levels.fixed,
            primary=self.levels.primary,
            timing=self.levels.timing,
            experience=self.levels.experience,
            cost_types=_ids(self.effect, "CostTypes"),
            attributes={
                "strength": _int(self.gem, "Str"),
                "dexterity": _int(self.gem, "Dex"),
                "intelligence": _int(self.gem, "Int"),
            },
            tier=_int(self.gem, "CraftingLevel"),
            support=self.support,
        )
        if self.evidence is not None:
            for key, gaps in self.evidence.missing.items():
                _add_finding(
                    findings, "review", "missing_secondary_levels", owner=key, levels=sorted(gaps)
                )
        return findings

    def _link_findings(self) -> list[dict[str, object]]:
        findings: list[dict[str, object]] = []
        secondary = [game_id(other) for other in self.additional]
        actual = _comma_fields(self.arguments.get("additional_skill_ids", ""))
        tier = _int(self.gem, "CraftingLevel")
        if actual != secondary or not _numeric(self.arguments.get("gem_tier"), tier):
            _add_finding(
                findings,
                "error",
                "wrong_effect_links_or_tier",
                expected_secondary=secondary,
                actual_secondary=actual,
                expected_tier=tier,
                actual_tier=self.arguments.get("gem_tier"),
            )
        return findings

    def _property_findings(self) -> list[dict[str, object]]:
        findings: list[dict[str, object]] = []
        expected_cast = None if self.support else _number(self.effect, "CastTime") / 1000
        expected_speed = self.source.projectile_speed(self.effect)
        if not _numeric(self.arguments.get("projectile_speed"), expected_speed):
            _add_finding(
                findings,
                "error",
                "wrong_projectile_speed",
                expected=expected_speed,
                actual=self.arguments.get("projectile_speed"),
            )
        if (self.arguments.get("is_support") == "True") != self.support or not _numeric(
            self.arguments.get("cast_time"), expected_cast
        ):
            _add_finding(
                findings,
                "error",
                "wrong_support_or_cast_time",
                expected_cast_time=expected_cast,
                actual=self.arguments.get("cast_time"),
            )
        return findings

    def _commands(self, findings: list[dict[str, object]]) -> Row | None:
        active = _record_like(self.effect, "ActiveSkill")
        for granted in (self.effect, *self.additional):
            if not is_command(granted):
                continue
            target = command_target(self.source.rr, granted)
            if target is None:
                _add_finding(
                    findings, "review", "unresolved_minion_command", command=game_id(granted)
                )
            elif granted == self.effect:
                active = _record_like(target, "ActiveSkill")
        return active

    def _description_findings(self, findings: list[dict[str, object]]) -> None:
        active = self._commands(findings)
        description = (
            "<br>".join(_text(active, "Description").splitlines()) if active is not None else ""
        )
        if not description and self.support:
            description = _text(self.variant, "SupportText")
        with use_data_context(self.source.data_context):
            findings.extend(check_description(self.arguments, description))
        if re.search(r"\{\d+\}", self.arguments["name"]):
            _add_finding(findings, "review", "unresolved_name_placeholder")
        if any(
            "[DNT" in value or "[UNUSED" in value or "<<" in value
            for key, value in self.arguments.items()
            if key.startswith(
                ("skill_section", "quality_type", "gem_description", "active_skill_name")
            )
        ):
            _add_finding(findings, "review", "unlocalized_tooltip")

    def _quality_findings(self) -> list[dict[str, object]]:
        findings: list[dict[str, object]] = []
        quality_match = self.source.index_for(
            "GrantedEffectQualityStats.dat64", "GrantedEffectsKey"
        ).get(self.effect)
        self.quality = list(quality_match) if isinstance(quality_match, IndexResult) else []
        if not self.arguments.get("quality_type1_stat_text") and any(
            any(_numbers(row, "StatsValuesPermille")) or any(_numbers(row, "AltStatValuesPermille"))
            for row in self.quality
        ):
            _add_finding(findings, "review", "quality_has_no_display_text")
        return findings

    def _owner_section_findings(self, findings: list[dict[str, object]]) -> None:
        owners: dict[str, Row] = {}
        for granted in (self.effect, *self.additional):
            candidates: list[DatRecord] = []
            stat_set = _record(granted, "StatSet")
            if stat_set is not None:
                candidates.append(stat_set)
            candidates.extend(_dat_records(granted, "AdditionalStatSets"))
            for stat_set in candidates:
                if not hidden_stat_set(stat_set):
                    owners[game_id(stat_set)] = stat_set
        findings.extend(
            _section_findings(
                self.arguments,
                owners,
                dict(self.source.index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")),
                self.evidence.text if self.evidence is not None else {},
                primary=self.owner,
            )
        )

    def _evidence_findings(self) -> list[dict[str, object]]:
        if self.evidence is None:
            return []
        findings: list[dict[str, object]] = []
        for message in self.evidence.warnings:
            _add_finding(findings, "review", "renderer_warning", message=message)
        if self.evidence.partial_inputs:
            inputs = sorted(self.evidence.partial_inputs)
            _add_finding(
                findings,
                "review",
                "partial_translation_inputs",
                stats=inputs,
                message="Translation assumed zero for missing inputs: " + ", ".join(inputs),
            )
        if self.evidence.untranslated:
            # Missing CSD text for a private flag does not imply a missing
            # tooltip. Require positive evidence before excluding a stat.
            index = self.source.index_for("Stats.dat64", "Id")
            unresolved: list[str] = []
            for key in sorted(self.evidence.untranslated):
                rows = index.get(key, ())
                if len(rows) != 1 or rows[0]["IsPublic"] is not False:
                    unresolved.append(key)
            if unresolved:
                _add_finding(
                    findings,
                    "review",
                    "untranslated_public_stats",
                    stats=unresolved,
                    message="Missing translation for public or unresolved stats: "
                    + ", ".join(unresolved),
                )
        return findings

    def _stat_findings(self) -> list[dict[str, object]]:
        return check_stats(
            self.arguments,
            self.owner,
            self.levels.primary,
            self.quality,
            fixed_level=self.levels.fixed,
        )


def variant_findings(
    source: _CheckSource,
    arguments: Mapping[str, str],
    gem: Row,
    variant: Row,
    evidence: SectionEvidence | None,
) -> list[dict[str, object]]:
    return _VariantAudit(source, arguments, gem, variant, evidence).run()
