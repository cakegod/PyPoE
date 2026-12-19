"""Summarize translated skill rows independently of either game's wiki layout."""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from itertools import starmap
from typing import TYPE_CHECKING, TypedDict, Unpack, cast

from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.game.formats.translations import StatInput, StatNumber, StatRange, TranslationFile
from pypoe.support.options import validate_options
from pypoe.wiki.game_id import game_id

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


@dataclass(frozen=True, slots=True)
class _Translator:
    tf: TranslationFile
    language: str
    missing: type[Warning]
    untranslated: set[str] | None

    def translate(self, stats: StatValues) -> dict[StatIds, _Translation]:
        return _translate(self.tf, self.language, stats, self.missing, self.untranslated)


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


@dataclass(slots=True)
class _Prepared:
    base: StatValues
    rows: list[dict[StatIds, _Translation]]
    fields: list[dict[str, object]]
    order: dict[StatIds, int]


@dataclass(slots=True)
class _ProgressionView:
    prepared: _Prepared
    initial: dict[StatIds, _Translation]
    varying: set[StatIds]
    fixed: dict[StatIds, _Translation]
    fixed_ids: frozenset[str]
    varying_ids: frozenset[str]
    keys: list[StatIds]
    translator: _Translator
    first: int
    last: int
    warn_missing_range: Callable[[str], None]


def _level_fields(
    level: SkillLevel, effect_fields: tuple[str, ...], stat_fields: tuple[str, ...]
) -> dict[str, object]:
    attributes: dict[str, object] = {}
    if level.effect is not None:
        for key in effect_fields:
            attributes[key] = level.effect[key]
    for key in stat_fields:
        attributes[key] = level.stats[key]
    return attributes


def _prepare_levels(
    levels: Sequence[SkillLevel],
    stat_set: DatRecord | Mapping[str, object],
    options: _SkillProgressionOptions,
    translator: _Translator,
) -> _Prepared:
    base = StatValues.from_set(stat_set)
    rows: list[dict[StatIds, _Translation]] = []
    fields: list[dict[str, object]] = []
    order: dict[StatIds, int] = {}
    for level in levels:
        fields.append(_level_fields(level, options["effect_fields"], options["stat_fields"]))
        groups = translator.translate(base.at_level(level.stats))
        order.update((ids, group.order) for ids, group in groups.items())
        rows.append(groups)
    return _Prepared(base, rows, fields, order)


def _varying_groups(
    rows: list[dict[StatIds, _Translation]], order: dict[StatIds, int]
) -> set[StatIds]:
    initial = rows[0]
    return {
        ids
        for ids in order
        if ids not in initial
        or any(ids not in row or row[ids].values != initial[ids].values for row in rows[1:])
    }


def _constant_stats(base: StatValues, varying: set[StatIds]) -> tuple[StatValues, frozenset[str]]:
    varying_ids = frozenset(key for ids in varying for key in ids)
    constants = StatValues(tuple(key for key in base.tags if key not in varying_ids), base.values)
    return constants, varying_ids


def _make_view(
    prepared: _Prepared,
    translator: _Translator,
    options: _SkillProgressionOptions,
) -> _ProgressionView:
    initial = prepared.rows[0]
    varying = _varying_groups(prepared.rows, prepared.order)
    constants, varying_ids = _constant_stats(prepared.base, varying)
    fixed = translator.translate(constants)
    fixed_ids = frozenset(key for ids in fixed for key in ids)
    initial.update(fixed)
    prepared.order.update((ids, group.order) for ids, group in fixed.items())
    keys = sorted(prepared.order, key=lambda ids: (prepared.order[ids], "__".join(ids)))
    return _ProgressionView(
        prepared,
        initial,
        varying,
        fixed,
        fixed_ids,
        varying_ids,
        keys,
        translator,
        options["first"],
        options["last"],
        options["warn_missing_range"],
    )


def _common_fields(fields: list[dict[str, object]]) -> dict[str, object]:
    return {
        key: value
        for key, value in fields[0].items()
        if all(key in row and row[key] == value for row in fields[1:])
    }


def _apply_duration(view: _ProgressionView, common: dict[str, object]) -> None:
    # Duration participates both as a translated stat and a numeric field.
    duration = ("base_skill_effect_duration",)
    if duration in view.varying:
        for row, attributes in zip(view.prepared.rows, view.prepared.fields, strict=True):
            if duration in row:
                attributes["BaseDuration"] = row[duration].values[0]
    elif duration in view.initial:
        common["BaseDuration"] = view.initial[duration].values[0]


def _range_line(
    view: _ProgressionView,
    ids: StatIds,
    low: _Translation | None,
    high: _Translation | None,
) -> str | None:
    zero = (0,) * len(ids)
    ranges: list[StatInput] = list(
        starmap(
            StatRange,
            zip(low.values if low else zero, high.values if high else zero, strict=True),
        )
    )
    translated = view.translator.tf.get_translation(
        ids, ranges, lang=view.translator.language
    ).lines
    return translated[0] if translated and translated[0] else None


def _summary_block(view: _ProgressionView, common: dict[str, object]) -> StatBlock:
    lines: list[str] = []
    values: list[tuple[str, StatNumber]] = []
    for ids in view.keys:
        if ids not in view.varying or ids in view.fixed:
            group = view.initial[ids]
            values.extend(zip(ids, group.values, strict=True))
            if group.text and view.varying_ids.isdisjoint(ids):
                lines.append(group.text)
            continue
        low = view.prepared.rows[view.first].get(ids)
        high = view.prepared.rows[view.last].get(ids)
        if low is None and high is None:
            view.warn_missing_range("__".join(ids))
            continue
        translated = _range_line(view, ids, low, high)
        if translated is not None:
            lines.append(translated)
    return StatBlock(common, tuple(lines), tuple(values))


def _build_changes(view: _ProgressionView, common: dict[str, object]) -> list[StatBlock]:
    dynamic = [ids for ids in view.keys if ids in view.varying]
    changes: list[StatBlock] = []
    for row, attributes in zip(view.prepared.rows, view.prepared.fields, strict=True):
        present = [ids for ids in dynamic if ids in row]
        changes.append(
            StatBlock(
                {key: value for key, value in attributes.items() if key not in common},
                tuple(row[ids].text for ids in present if row[ids].text),
                tuple(
                    (key, value)
                    for ids in present
                    for key, value in zip(ids, row[ids].values, strict=True)
                    if key not in view.fixed_ids
                ),
            )
        )
    return changes


def skill_progression(
    levels: Sequence[SkillLevel],
    stat_set: DatRecord | Mapping[str, object],
    tf: TranslationFile,
    language: str,
    **options: Unpack[_SkillProgressionOptions],
) -> SkillProgression:
    """Classify changes over all levels, then describe the visible range.

    A translation can consume several stats. Its identity is the ordered tuple
    of contributing IDs. Changing presence counts as a change in value.

    Returns:
        The computed value.
    """
    validate_options("skill_progression", options, _SkillProgressionOptions)
    translator = _Translator(
        tf,
        language,
        options.get("missing", UserWarning),
        options.get("untranslated"),
    )
    prepared = _prepare_levels(levels, stat_set, options, translator)
    view = _make_view(prepared, translator, options)
    common = _common_fields(view.prepared.fields)
    _apply_duration(view, common)
    summary = _summary_block(view, common)
    changes = _build_changes(view, common)
    return SkillProgression(summary, tuple(zip(levels, changes, strict=True)))
