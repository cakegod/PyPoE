"""Summarize translated skill rows independently of either game's wiki layout."""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from itertools import starmap
from typing import TYPE_CHECKING, cast

from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.game.formats.translations import StatInput, StatNumber, StatRange, TranslationFile
from PyPoE.wiki.game_id import game_id

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

StatIds = tuple[str, ...]
StatPairs = tuple[tuple[str, StatNumber], ...]


def _list(row: DatRecord | Mapping[str, object], key: str) -> list[object]:
    value = row[key]
    if isinstance(value, (list, IndexResult)):
        return list(cast("Iterable[object]", value))
    return []


def _number(value: object) -> StatNumber:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    msg = f"Expected a numeric stat value, got {type(value).__name__}"
    raise TypeError(msg)


@dataclass(frozen=True, slots=True)
class StatValues:
    """The tags to translate and all their values, including companion stats."""

    tags: StatIds
    values: dict[str, StatNumber]

    @classmethod
    def from_set(cls, row: DatRecord | Mapping[str, object]) -> StatValues:
        # Implicit stats are flags. Repeated flags still contribute exactly one.
        values: dict[str, StatNumber] = {}
        for stat in _list(row, "ImplicitStats"):
            if stat is not None:
                values[game_id(stat)] = 1
        implicit = tuple(values)
        tags: list[str] = []
        for stat, amount in zip(
            _list(row, "ConstantStats"), _list(row, "ConstantStatsValues"), strict=False
        ):
            if stat is not None:
                key = game_id(stat)
                tags.append(key)
                values[key] = values.get(key, 0) + _number(amount)
        return cls(tuple(dict.fromkeys((*tags, *implicit))), values)

    def at_level(self, row: DatRecord | Mapping[str, object]) -> StatValues:
        values = self.values.copy()
        tags: list[str] = []
        # A FloatStats slot can lack a value. Never shift the adjacent arrays.
        for keys, amounts in (
            ("FloatStats", "BaseResolvedValues"),
            ("AdditionalStats", "AdditionalStatsValues"),
        ):
            for stat, amount in zip(_list(row, keys), _list(row, amounts), strict=False):
                if stat is not None:
                    key = game_id(stat)
                    tags.append(key)
                    values[key] = values.get(key, 0) + _number(amount)
        return StatValues(tuple(key for key in tags if values[key]), values)


@dataclass(frozen=True, slots=True)
class SkillLevel:
    number: int
    effect: DatRecord | Mapping[str, object] | None
    stats: DatRecord | Mapping[str, object]


@dataclass(frozen=True, slots=True)
class StatBlock:
    fields: dict[str, object]
    lines: tuple[str, ...]
    values: StatPairs


@dataclass(frozen=True, slots=True)
class SkillProgression:
    summary: StatBlock
    levels: tuple[tuple[SkillLevel, StatBlock], ...]


@dataclass(frozen=True, slots=True)
class _Translation:
    values: tuple[StatNumber, ...]
    text: str
    order: int


def _translate(
    tf: TranslationFile,
    language: str,
    stats: StatValues,
    missing: type[Warning],
    untranslated: set[str] | None = None,
) -> dict[StatIds, _Translation]:
    if not stats.tags:
        return {}
    result = tf.get_translation(stats.tags, stats.values, lang=language)
    groups: dict[StatIds, _Translation] = {}
    for match in result.matches:
        ids, values = match.translation.ids, match.inputs
        text, order = match.text, match.translation.tf_index
        # TranslationResult fills unused slots with zero. Keep each nonzero pair together.
        pairs = [(key, value) for key, value in zip(ids, values, strict=True) if value]
        if pairs:
            keys, numbers = zip(*pairs, strict=True)
            # Single-level inputs contain only scalar values.
            scalar_values = tuple(
                _number(value)
                for value in cast("tuple[object, ...]", numbers)
                if not isinstance(value, StatRange)
            )
            groups[keys] = _Translation(scalar_values, text, order)
    for key, value in result.missing:
        if not tf.suppresses(key):
            if untranslated is not None:
                untranslated.add(key)
            warnings.warn(f"Missing translation for {key}", missing, stacklevel=2)
        groups[key,] = _Translation((_number(value),), "", -1)
    return groups


def skill_progression(
    levels: Sequence[SkillLevel],
    stat_set: DatRecord | Mapping[str, object],
    tf: TranslationFile,
    language: str,
    *,
    effect_fields: tuple[str, ...],
    stat_fields: tuple[str, ...],
    first: int,
    last: int,
    warn_missing_range: Callable[[str], None],
    missing: type[Warning] = UserWarning,
    untranslated: set[str] | None = None,
) -> SkillProgression:
    """Classify changes over all levels, then describe the visible range.

    A translation can consume several stats. Its identity is the ordered tuple
    of contributing IDs. Changing presence counts as a change in value.

    Returns:
        The computed value."""
    base = StatValues.from_set(stat_set)
    rows: list[dict[StatIds, _Translation]] = []
    fields: list[dict[str, object]] = []
    order: dict[StatIds, int] = {}
    for level in levels:
        attributes: dict[str, object] = {}
        if level.effect is not None:
            for key in effect_fields:
                attributes[key] = level.effect[key]
        for key in stat_fields:
            attributes[key] = level.stats[key]
        fields.append(attributes)
        groups = _translate(tf, language, base.at_level(level.stats), missing, untranslated)
        order.update((ids, group.order) for ids, group in groups.items())
        rows.append(groups)

    initial = rows[0]
    varying = {
        ids
        for ids in order
        if ids not in initial
        or any(ids not in row or row[ids].values != initial[ids].values for row in rows[1:])
    }
    varying_ids = {key for ids in varying for key in ids}
    constants = StatValues(tuple(key for key in base.tags if key not in varying_ids), base.values)
    fixed = _translate(tf, language, constants, missing, untranslated)
    fixed_ids = {key for ids in fixed for key in ids}
    initial.update(fixed)
    order.update((ids, group.order) for ids, group in fixed.items())
    keys = sorted(order, key=lambda ids: (order[ids], "__".join(ids)))

    common = {
        key: value
        for key, value in fields[0].items()
        if all(key in row and row[key] == value for row in fields[1:])
    }
    # Duration participates both as a translated stat and a numeric field.
    duration = ("base_skill_effect_duration",)
    if duration in varying:
        for row, attributes in zip(rows, fields, strict=True):
            if duration in row:
                attributes["BaseDuration"] = row[duration].values[0]
    elif duration in initial:
        common["BaseDuration"] = initial[duration].values[0]

    lines: list[str] = []
    values: list[tuple[str, StatNumber]] = []
    for ids in keys:
        if ids not in varying or ids in fixed:
            group = initial[ids]
            values.extend(zip(ids, group.values, strict=True))
            if group.text and varying_ids.isdisjoint(ids):
                lines.append(group.text)
            continue

        low, high = rows[first].get(ids), rows[last].get(ids)
        if low is None and high is None:
            warn_missing_range("__".join(ids))
            continue
        zero = (0,) * len(ids)
        ranges: list[StatInput] = list(
            starmap(
                StatRange,
                zip(low.values if low else zero, high.values if high else zero, strict=True),
            )
        )
        translated = tf.get_translation(ids, ranges, lang=language).lines
        if translated and translated[0]:
            lines.append(translated[0])

    summary = StatBlock(common, tuple(lines), tuple(values))
    changes: list[StatBlock] = []
    dynamic = [ids for ids in keys if ids in varying]
    for row, attributes in zip(rows, fields, strict=True):
        present = [ids for ids in dynamic if ids in row]
        changes.append(
            StatBlock(
                {key: value for key, value in attributes.items() if key not in common},
                tuple(row[ids].text for ids in present if row[ids].text),
                tuple(
                    (key, value)
                    for ids in present
                    for key, value in zip(ids, row[ids].values, strict=True)
                    if key not in fixed_ids
                ),
            )
        )
    return SkillProgression(summary, tuple(zip(levels, changes, strict=True)))
