"""Turn game tables into a skill's constant stats and per-level changes."""

import warnings
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, NamedTuple

StatIds = tuple[str, ...]
StatValue = int | float
StatPairs = tuple[tuple[str, StatValue], ...]


@dataclass(frozen=True, slots=True)
class SkillStats:
    fields: dict[str, Any]
    lines: tuple[str, ...]
    values: StatPairs


@dataclass(frozen=True, slots=True)
class SkillLevel:
    number: int
    requirement: StatValue | None
    stats: SkillStats


@dataclass(frozen=True, slots=True)
class SkillProgression:
    """The displayed range ends at max_level. Extra levels remain available."""

    summary: SkillStats
    levels: tuple[SkillLevel, ...]
    max_level: int


@dataclass(frozen=True, slots=True)
class _Translation:
    values: tuple[StatValue, ...]
    line: str
    order: int


class _Level(NamedTuple):
    number: int
    requirement: StatValue | None
    fields: dict[str, Any]
    stats: dict[StatIds, _Translation]


def skill_rows(reader, effect, fields, *, carry_forward: bool):
    """Align the two tables by level, respecting the game's sparse-level rules."""
    effects = reader["GrantedEffectsPerLevel.dat64"].lookup("GrantedEffect", effect)
    stat_sets = reader["GrantedEffectStatSetsPerLevel.dat64"].lookup("StatSet", effect["StatSet"])
    by_level = {row["Level"]: row for row in effects}
    by_gem_level = {row["GemLevel"]: row for row in stat_sets}
    numbers = by_gem_level.keys()
    if carry_forward:
        numbers = numbers | by_level.keys()

    previous = stats = None
    for number in sorted(numbers):
        previous = by_level.get(number, previous if carry_forward else None)
        stats = by_gem_level.get(number, stats)
        if carry_forward and (previous is None or stats is None):
            return
        requirement = (
            max(previous["PlayerLevelReq"], stats["PlayerLevelReq"]) if carry_forward else None
        )
        attributes = {}
        for source in (previous, stats):
            if source is not None:
                attributes.update((key, source[key]) for key in fields if key in source.keys())
        yield number, requirement, attributes, stats


def _translate(translate, tags, values) -> dict[StatIds, _Translation]:
    """Keep stats that share a translation together, excluding zero placeholders."""
    result = translate(tags=tags, values=values, full_result=True)
    lines = {}
    for ids, numbers, line, order in zip(
        result.found_ids, result.values, result.found_lines, result.tf_indices
    ):
        pairs = [(key, value) for key, value in zip(ids, numbers) if value]
        if pairs:
            keys, nonzero = zip(*pairs)
            lines[keys] = _Translation(nonzero, line, order)
    for key, value in result.missing:
        warnings.warn(f"Missing translation for {key}")
        lines[(key,)] = _Translation((value,), "", -1)
    return lines


def _stat_values(rows, values):
    return [(row["Id"], value) for row, value in zip(rows, values)]


def _range_text(translate, ids, first, last):
    if first is None and last is None:
        return ""
    zero = (0,) * len(ids)
    ranges = list(zip(first.values if first else zero, last.values if last else zero))
    lines = translate(tags=list(ids), values=ranges)
    return lines[0] if lines else ""


def skill_progression(
    rows: Iterable, stat_set, translate: Callable, max_level: int | None = None
) -> SkillProgression | None:
    """Derive a progression from aligned effect rows and a localized translator.

    Each row supplies a level, a player requirement, ordinary numeric fields and
    a stat-set row. A stat that appears or disappears counts as a change too.
    """
    constants = _stat_values(stat_set["ConstantStats"], stat_set["ConstantStatsValues"])
    constants.extend((row["Id"], 1) for row in stat_set["ImplicitStats"])
    levels = []
    order = {}
    for number, requirement, fields, row in rows:
        pairs = _stat_values(row["FloatStats"], row["BaseResolvedValues"])
        pairs += _stat_values(row["AdditionalStats"], row["AdditionalStatsValues"])
        totals = Counter()
        for key, value in pairs + constants:
            totals[key] += value
        tags = [key for key, _ in pairs if totals[key]]
        stats = _translate(translate, tags, totals)
        order.update((ids, stat.order) for ids, stat in stats.items())
        levels.append(_Level(number, requirement, dict(fields), stats))

    if not levels:
        return None

    max_level = len(levels) if max_level is None else min(max_level, len(levels))
    first = levels[0].stats
    last = levels[max_level - 1].stats
    varying = {
        ids
        for ids in order
        if ids not in first
        or any(
            ids not in stats or stats[ids].values != first[ids].values
            for _, _, _, stats in levels[1:]
        )
    }
    changing_ids = {key for ids in varying for key in ids}
    fixed = _translate(
        translate, [key for key, _ in constants if key not in changing_ids], dict(constants)
    )
    constant_ids = {key for ids in fixed for key in ids}
    first.update(fixed)
    order.update((ids, stat.order) for ids, stat in fixed.items())
    keys = sorted(order, key=lambda ids: (order[ids], ids))

    # Duration participates both as a translated stat and a numeric field.
    duration = ("base_skill_effect_duration",)
    for level in levels:
        if duration in level.stats:
            level.fields["BaseDuration"] = level.stats[duration].values[0]
    common = {
        key: value
        for key, value in levels[0].fields.items()
        if all(key in level.fields and level.fields[key] == value for level in levels[1:])
    }

    lines = []
    values = []
    for ids in keys:
        if ids in varying:
            line = _range_text(translate, ids, first.get(ids), last.get(ids))
        else:
            values.extend(zip(ids, first[ids].values))
            line = "" if changing_ids.intersection(ids) else first[ids].line
        if line:
            lines.append(line)
    summary = SkillStats(common, tuple(lines), tuple(values))

    progression = []
    for number, requirement, fields, stats in levels:
        current = [(ids, stats[ids]) for ids in keys if ids in varying and ids in stats]
        changes = SkillStats(
            {key: value for key, value in fields.items() if key not in common},
            tuple(stat.line for _, stat in current if stat.line),
            tuple(
                (key, value)
                for ids, stat in current
                for key, value in zip(ids, stat.values)
                if key not in constant_ids
            ),
        )
        progression.append(SkillLevel(number, requirement, changes))
    return SkillProgression(summary, tuple(progression), max_level)
