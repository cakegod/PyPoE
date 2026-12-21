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
    from collections.abc import Callable, Iterator, Mapping, Sequence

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


def _add_stats(
    row: DatRecord | Mapping[str, object], keys: str, amounts: str, values: dict[str, StatNumber]
) -> Iterator[str]:
    # Pair before skipping empty DAT slots so adjacent fields cannot shift.
    for stat, amount in zip(_list(row, keys), _list(row, amounts), strict=False):
        if stat is not None:
            key = game_id(stat)
            values[key] = values.get(key, 0) + _number(amount)
            yield key


@dataclass(frozen=True, slots=True)
class StatValues:
    """The tags to translate and all their values, including companion stats."""

    tags: StatIds
    values: dict[str, StatNumber]

    @classmethod
    def from_set(cls, row: DatRecord | Mapping[str, object]) -> StatValues:
        # Implicit stats are flags. Repeated flags still contribute exactly one.
        flags = (game_id(stat) for stat in _list(row, "ImplicitStats") if stat is not None)
        values: dict[str, StatNumber] = dict.fromkeys(flags, 1)
        implicit = tuple(values)
        tags = _add_stats(row, "ConstantStats", "ConstantStatsValues", values)
        return cls(tuple(dict.fromkeys((*tags, *implicit))), values)

    def at_level(self, row: DatRecord | Mapping[str, object]) -> StatValues:
        values = self.values.copy()
        tags = (
            *_add_stats(row, "FloatStats", "BaseResolvedValues", values),
            *_add_stats(row, "AdditionalStats", "AdditionalStatsValues", values),
        )
        return StatValues(tags, values)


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


@dataclass(slots=True)
class _Descriptions:
    tf: TranslationFile
    language: str
    options: _SkillProgressionOptions

    def translate(self, stats: StatValues) -> _Groups:
        groups: _Groups = {}
        if not bool(stats.tags):
            return groups
        result = self.tf.get_translation(stats.tags, stats.values, lang=self.language)
        for match in result.matches:
            # A zero companion still identifies the same description at the next level.
            ids = tuple(match.translation.ids)
            values = tuple(map(_number, match.inputs))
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
        pairs = zip(
            first.values if bool(first) else zero, last.values if bool(last) else zero, strict=True
        )
        ranges: list[StatInput] = list(starmap(StatProgression, pairs))
        lines = self.tf.get_translation(ids, ranges, lang=self.language).lines
        return lines[0] if bool(lines) else ""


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


def _level_fields(
    level: SkillLevel, stats: StatValues, options: _SkillProgressionOptions
) -> dict[str, object]:
    fields = {key: level.stats[key] for key in options["stat_fields"]}
    if level.effect is not None:
        fields = {key: level.effect[key] for key in options["effect_fields"]} | fields
    if bool(duration := stats.values.get("base_skill_effect_duration")):
        fields["BaseDuration"] = duration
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

    def __init__(self, levels: Sequence[SkillLevel], base: StatValues, text: _Descriptions) -> None:
        samples = [base.at_level(level.stats) for level in levels]
        self.rows = _level_stats(samples, base, text)
        self.fields = [
            _level_fields(lv, s, text.options) for lv, s in zip(levels, samples, strict=True)
        ]
        self.text = text
        first, rest = self.rows[0], self.rows[1:]
        order = {ids: group.order for row in self.rows for ids, group in row.items()}
        varying = {
            ids
            for ids in order
            if ids not in first
            or any(ids not in row or row[ids].values != first[ids].values for row in rest)
        }
        self.varying_ids = {key for ids in varying for key in ids}
        self.static = {ids: group for ids, group in first.items() if ids not in varying}
        self.fixed_ids = {key for ids in self.static for key in ids}
        self.keys = sorted(order, key=lambda ids: (order[ids], "__".join(ids)))
        self.dynamic = [ids for ids in self.keys if ids in varying]

    def summary(self, common: dict[str, object]) -> StatBlock:
        lines: list[str] = []
        values: dict[str, StatNumber] = {}
        for ids in self.keys:
            if bool(group := self.static.get(ids)):
                values.update(zip(ids, group.values, strict=True))
                if bool(group.text) and self.varying_ids.isdisjoint(ids):
                    lines.append(group.text)
            elif bool(line := self.text.range_line(ids, self.rows)):
                lines.append(line)
        return StatBlock(
            common, tuple(lines), tuple((key, v) for key, v in values.items() if bool(v))
        )

    def changes(
        self, row: _Groups, fields: dict[str, object], common: dict[str, object]
    ) -> StatBlock:
        varying = {key: value for key, value in fields.items() if key not in common}
        lines: list[str] = []
        values: dict[str, StatNumber] = {}
        for ids in self.dynamic:
            if (group := row.get(ids)) is None:
                continue
            if bool(group.text):
                lines.append(group.text)
            values.update(zip(ids, group.values, strict=True))
        pairs = tuple(
            (key, value)
            for key, value in values.items()
            if (bool(value) and key not in self.fixed_ids)
        )
        return StatBlock(varying, tuple(lines), pairs)


def _level_stats(
    samples: Sequence[StatValues], base: StatValues, text: _Descriptions
) -> list[_Groups]:
    rows: list[_Groups] = []
    previous = None
    touched = {key for sample in samples for key in sample.tags}
    fixed = tuple(k for k in base.tags if k not in touched and text.tf.independent_stat(k))
    constants = text.translate(StatValues(fixed, base.values))
    shared = tuple(key for key in base.tags if key not in fixed)
    for sample in samples:
        stats = StatValues(tuple(dict.fromkeys(shared + sample.tags)), sample.values)
        # Sparse level tables often carry the same values through many levels.
        rows.append(rows[-1] if stats == previous else constants | text.translate(stats))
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
    if not bool(levels):
        raise ValueError("Skill progression requires at least one level")
    text = _Descriptions(tf, language, options)
    progression = _Progression(levels, StatValues.from_set(stat_set), text)
    common = _common_fields(progression.fields)
    summary = progression.summary(common)
    changes = tuple(
        (level, progression.changes(row, attributes, common))
        for level, row, attributes in zip(levels, progression.rows, progression.fields, strict=True)
    )
    return SkillProgression(summary, changes)
