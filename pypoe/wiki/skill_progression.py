"""Summarize translated skill rows independently of either game's wiki layout."""

import warnings
from dataclasses import dataclass
from itertools import starmap
from typing import TYPE_CHECKING, TypedDict, Unpack, cast, final

from pypoe.game.formats.dat import DatRecord
from pypoe.game.formats.translations import StatInput, StatNumber, StatProgression, TranslationFile
from pypoe.support.options import validate_options
from pypoe.wiki.game_id import game_id

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

StatIds = tuple[str, ...]
StatPairs = tuple[tuple[str, StatNumber], ...]


def _list(row: DatRecord | Mapping[str, object], key: str) -> Sequence[object]:
    value = row.get(key)
    if value is None:
        return ()
    if isinstance(value, (list, tuple)) and not isinstance(value, DatRecord):
        return cast("Sequence[object]", value)
    raise TypeError(f"Expected a list in {key}, got {type(value).__name__}")


def _number(value: object) -> StatNumber:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    raise TypeError(f"Expected a numeric stat value, got {type(value).__name__}")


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


class _SkillProgressionRequired(TypedDict):
    effect_fields: tuple[str, ...]
    stat_fields: tuple[str, ...]
    first: int
    last: int
    warn_missing_range: Callable[[str], None]


class _SkillProgressionOptions(_SkillProgressionRequired, total=False):
    missing: type[Warning]
    untranslated: set[str] | None


_Groups = dict[StatIds, _Translation]
_DURATION = ("base_skill_effect_duration",)


@dataclass(slots=True)
class _Descriptions:
    tf: TranslationFile
    language: str
    options: _SkillProgressionOptions

    def translate(self, stats: StatValues) -> _Groups:
        groups: _Groups = {}
        if not stats.tags:
            return groups
        result = self.tf.get_translation(stats.tags, stats.values, lang=self.language)
        for match in result.matches:
            # One description can consume several stats. Omit unused zero slots
            # from both the identity and the values, keeping their order aligned.
            pairs = [
                (key, _number(value))
                for key, value in zip(match.translation.ids, match.inputs, strict=True)
                if value
            ]
            if pairs:
                ids, values = zip(*pairs, strict=True)
                groups[ids] = _Translation(values, match.text, match.translation.tf_index)
        for key, value in result.missing:
            if not self.tf.suppresses(key):
                if (missing := self.options.get("untranslated")) is not None:
                    missing.add(key)
                warnings.warn(
                    f"Missing translation for {key}",
                    self.options.get("missing", UserWarning),
                    stacklevel=2,
                )
            groups[key,] = _Translation((_number(value),), "", -1)
        return groups

    def range_line(self, ids: StatIds, rows: list[_Groups]) -> str:
        first, last = rows[self.options["first"]].get(ids), rows[self.options["last"]].get(ids)
        if first is None and last is None:
            self.options["warn_missing_range"]("__".join(ids))
            return ""
        zero = (0,) * len(ids)
        pairs = zip(first.values if first else zero, last.values if last else zero, strict=True)
        ranges: list[StatInput] = list(starmap(StatProgression, pairs))
        lines = self.tf.get_translation(ids, ranges, lang=self.language).lines
        return lines[0] if lines else ""


def level_axis(
    rows: Sequence[DatRecord | Mapping[str, object]], column: str
) -> dict[int, DatRecord | Mapping[str, object]]:
    """Index one owner's level rows without treating row order as the level key.

    Returns:
        Rows keyed by their integer level number.

    Raises:
        ValueError: A level is missing, non-integer or duplicated.
    """
    result: dict[int, DatRecord | Mapping[str, object]] = {}
    for row in rows:
        level = row.get(column)
        if type(level) is not int or level in result:
            raise ValueError(f"Invalid or duplicate {column} {level!r}")
        result[level] = row
    return result


def _level_fields(level: SkillLevel, options: _SkillProgressionOptions) -> dict[str, object]:
    fields: dict[str, object] = {}
    if level.effect is not None:
        for key in options["effect_fields"]:
            fields[key] = level.effect[key]
    for key in options["stat_fields"]:
        fields[key] = level.stats[key]
    return fields


def _common_fields(rows: list[dict[str, object]]) -> dict[str, object]:
    first, rest = rows[0], rows[1:]
    return {
        key: value
        for key, value in first.items()
        if all(key in row and row[key] == value for row in rest)
    }


@final
class _Progression:
    """Group translated stats once, then use the same order for summary and levels."""

    def __init__(self, base: StatValues, rows: list[_Groups], text: _Descriptions) -> None:
        self.rows = rows
        self.text = text
        first, rest = rows[0], rows[1:]
        order = {ids: group.order for row in rows for ids, group in row.items()}
        varying = {
            ids
            for ids in order
            if ids not in first
            or any(ids not in row or row[ids].values != first[ids].values for row in rest)
        }
        self.varying_ids = {key for ids in varying for key in ids}
        # Keep companion values available when translating a constant description.
        constants = tuple(key for key in base.tags if key not in self.varying_ids)
        fixed = text.translate(StatValues(constants, base.values))
        self.fixed_ids = {key for ids in fixed for key in ids}
        self.static = {ids: group for ids, group in first.items() if ids not in varying} | fixed
        order.update((ids, group.order) for ids, group in fixed.items())
        self.keys = sorted(order, key=lambda ids: (order[ids], "__".join(ids)))
        self.dynamic = [ids for ids in self.keys if ids in varying]

    def summary(self, common: dict[str, object]) -> StatBlock:
        lines: list[str] = []
        values: list[tuple[str, StatNumber]] = []
        for ids in self.keys:
            if group := self.static.get(ids):
                values.extend(zip(ids, group.values, strict=True))
                if group.text and self.varying_ids.isdisjoint(ids):
                    lines.append(group.text)
            elif line := self.text.range_line(ids, self.rows):
                lines.append(line)
        if _DURATION in self.static and _DURATION not in self.dynamic:
            common["BaseDuration"] = self.static[_DURATION].values[0]
        return StatBlock(common, tuple(lines), tuple(values))

    def changes(
        self, row: _Groups, fields: dict[str, object], common: dict[str, object]
    ) -> StatBlock:
        varying = {key: value for key, value in fields.items() if key not in common}
        lines: list[str] = []
        values: list[tuple[str, StatNumber]] = []
        for ids in self.dynamic:
            if (group := row.get(ids)) is None:
                continue
            if ids == _DURATION:
                varying["BaseDuration"] = group.values[0]
            if group.text:
                lines.append(group.text)
            values.extend(
                (key, value)
                for key, value in zip(ids, group.values, strict=True)
                if key not in self.fixed_ids
            )
        return StatBlock(varying, tuple(lines), tuple(values))


def _level_stats(
    levels: Sequence[SkillLevel], base: StatValues, text: _Descriptions
) -> list[_Groups]:
    rows: list[_Groups] = []
    previous = None
    for level in levels:
        stats = base.at_level(level.stats)
        # Sparse level tables often carry the same values through many levels.
        rows.append(rows[-1] if stats == previous else text.translate(stats))
        previous = stats
    return rows


def skill_progression(
    levels: Sequence[SkillLevel],
    stat_set: DatRecord | Mapping[str, object],
    tf: TranslationFile,
    language: str,
    **options: Unpack[_SkillProgressionOptions],
) -> SkillProgression:
    """Classify changes over all levels, then describe the visible range.

    Returns:
        Common fields and summary text, followed by each level's changing fields.

    Raises:
        ValueError: No levels were supplied.
    """
    validate_options("skill_progression", options, _SkillProgressionOptions)
    if not levels:
        raise ValueError("Skill progression requires at least one level")
    text = _Descriptions(tf, language, options)
    base = StatValues.from_set(stat_set)
    rows = _level_stats(levels, base, text)
    progression = _Progression(base, rows, text)
    fields = [_level_fields(level, options) for level in levels]
    common = _common_fields(fields)
    summary = progression.summary(common)
    changes = tuple(
        (level, progression.changes(row, attributes, common))
        for level, row, attributes in zip(levels, rows, fields, strict=True)
    )
    return SkillProgression(summary, changes)
