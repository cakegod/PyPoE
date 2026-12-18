"""Read and translate the local and inherited stats of a PoE 2 skill section."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import takewhile
from types import MappingProxyType
from typing import TypeGuard

from PyPoE.game.formats.dat import DatRecord, IndexMap, IndexResult
from PyPoE.game.formats.translations import StatInput, StatNumber, StatRange, TranslationFile
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.skill_progression import SkillLevel, StatValues

Row = DatRecord | Mapping[str, object]
_MAX_LEVEL = 20


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def field(row: Row, key: str) -> object:
    """Read a field from a client row or a plain mapping used by reduced sources.

    Returns:
        The field value, or None when the row has no such field.
    """
    if isinstance(row, DatRecord):
        return row.get(key)
    return row.get(key)


def optional_record(value: object) -> Row | None:
    """Interpret a nullable foreign key, returning None for absent or scalar values.

    Returns:
        The referenced row, or None when the value is absent or not a row.
    """
    if value is None:
        return None
    if isinstance(value, DatRecord):
        return value
    if _is_mapping(value):
        return value
    if isinstance(value, IndexResult):
        if not value:
            return None
        return value.only()
    return None


def as_record(value: object) -> Row | None:
    """Interpret one resolved foreign key as a row, rejecting scalar values.

    Returns:
        The referenced row, or None when the foreign key is null.

    Raises:
        TypeError: The value is present but is not a row.
    """
    result = optional_record(value)
    if result is not None or value is None:
        return result
    msg = f"Expected a record row, got {type(value).__name__}"
    raise TypeError(msg)


def _as_list_record(item: object) -> Row | None:
    if item is None:
        return None
    if isinstance(item, DatRecord):
        return item
    if _is_mapping(item):
        return item
    if isinstance(item, IndexResult):
        return item.only() if item else None
    msg = f"Expected a record row, got {type(item).__name__}"
    raise TypeError(msg)


def as_records(value: object) -> list[Row]:
    """Interpret a resolved list column as rows, skipping null slots.

    Returns:
        The non-null rows in source order.

    Raises:
        TypeError: The value is not a row or a list of rows.
    """
    if value is None:
        return []
    if isinstance(value, DatRecord) or _is_mapping(value) or isinstance(value, IndexResult):
        record = optional_record(value)
        return [] if record is None else [record]
    if _is_list(value):
        rows: list[Row] = []
        for item in value:
            record = _as_list_record(item)
            if record is not None:
                rows.append(record)
        return rows
    msg = f"Expected a list of records, got {type(value).__name__}"
    raise TypeError(msg)


def record_field(row: Row, key: str) -> Row | None:
    return as_record(field(row, key))


def record_list_field(row: Row, key: str) -> list[Row]:
    return as_records(field(row, key))


def record_slots_field(row: Row, key: str) -> list[Row | None]:
    """Keep empty list slots so positional references and error indexes stay aligned.

    Returns:
        The row slots in source order, with None for null entries.
    """
    value = field(row, key)
    if value is None:
        return []
    if isinstance(value, IndexResult):
        return list(value)
    if _is_list(value):
        return [optional_record(item) for item in value]
    record = optional_record(value)
    return [record] if record is not None else []


def text_field(row: Row, key: str) -> str:
    value = field(row, key)
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    msg = f"Expected text in {key!r}, got {type(value).__name__}"
    raise TypeError(msg)


def optional_text_field(row: Row, key: str) -> str | None:
    value = field(row, key)
    if isinstance(value, str):
        return value
    if value is None:
        return None
    msg = f"Expected text in {key!r}, got {type(value).__name__}"
    raise TypeError(msg)


def int_field(row: Row, key: str, default: int | None = None) -> int | None:
    value = field(row, key)
    if type(value) is int:
        return value
    if value is None:
        return default
    msg = f"Expected integer in {key!r}, got {type(value).__name__}"
    raise TypeError(msg)


def bool_field(row: Row, key: str, *, default: bool = False) -> bool:
    value = field(row, key)
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if type(value) is int:
        return bool(value)
    msg = f"Expected boolean in {key!r}, got {type(value).__name__}"
    raise TypeError(msg)


def number_field(row: Row, key: str, default: float = 0) -> float:
    value = field(row, key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if value is None:
        return default
    msg = f"Expected number in {key!r}, got {type(value).__name__}"
    raise TypeError(msg)


def _values_list(value: object) -> list[object]:
    if value is None:
        return []
    if isinstance(value, IndexResult):
        return list(value)
    if _is_list(value):
        return list(value)
    msg = f"Expected a list of values, got {type(value).__name__}"
    raise TypeError(msg)


def value_list(row: Row, key: str) -> list[object]:
    return _values_list(field(row, key))


def level_axis(rows: Sequence[Row], column: str) -> dict[int, Row]:
    """Index one owner's level rows without treating row order as the level key.

    Returns:
        Rows keyed by their integer level number.

    Raises:
        ValueError: A level is missing, non-integer or duplicated.
    """
    result: dict[int, Row] = {}
    for row in rows:
        level = field(row, column)
        if type(level) is not int or level in result:
            msg = f"Invalid or duplicate {column} {level!r}"
            raise ValueError(msg)
        result[level] = row
    return result


def legacy_level_keys(levels: Collection[int]) -> list[int]:
    """The Item reader stops at the first missing presence flag.

    Returns:
        The consecutive level digits present from one onward.
    """
    return list(takewhile(levels.__contains__, range(1, len(levels) + 1)))


def single_gem_level(
    experience_type: Row | None,
    requirements: Mapping[int, Row],
    effects: Mapping[int, Row],
    primary: Mapping[int, Row],
) -> SkillLevel | None:
    """A fixed gem has one *item* level, even when its skill can scale further.

    Returns:
        The single fixed skill level, or None when no fixed level applies.
    """
    if experience_type is None or len(requirements) != 1:
        return None
    level = next(iter(requirements))
    if not 1 <= level <= _MAX_LEVEL or level not in effects:
        return None
    kind = game_id(experience_type)
    if kind == "GemProgressionSingleLevel" and level == 1 and 1 in primary:
        return _skill_level(1, effects[1], primary[1])
    if kind != f"FixedLevel{level}" or set(effects) != {level}:
        return None
    return _fixed_level(level, effects[level], primary)


def _fixed_level(level: int, effect: Row, primary: Mapping[int, Row]) -> SkillLevel | None:
    if set(primary) == {level}:
        return _skill_level(level, effect, primary[level])
    # Hydra has fixed level 8 timing and requirements. Its sole stat row at
    # level 1 contains no scaling data. Never borrow values from a different level.
    if set(primary) == {1} and not any(
        field(primary[1], key)
        for key in (
            "FloatStats",
            "AdditionalStats",
            "AdditionalFlags",
            "BaseMultiplier",
            "SpellCritChance",
            "AttackCritChance",
        )
    ):
        return _skill_level(level, effect, primary[1])
    return None


def _skill_level(number: int, effect: Row | None, stats: Row) -> SkillLevel:
    level = SkillLevel.__new__(SkillLevel)
    object.__setattr__(level, "number", number)
    object.__setattr__(level, "effect", effect)
    object.__setattr__(level, "stats", stats)
    return level


def lookup_rows(index: IndexMap, owner: Row) -> Sequence[Row]:
    """Look up a row key in an index, including plain rows used by reduced sources.

    Returns:
        The indexed rows, or an empty sequence when no row matches.
    """
    if isinstance(owner, DatRecord):
        rows = index.get(owner)
        return rows if rows is not None else ()
    for key, rows in index.items():
        if key == owner:
            return rows
    return ()


class SkillLevels:
    """Join the three client level tables by level number, never by row position."""

    timing: dict[int, Row]
    primary: dict[int, Row]
    experience: dict[int, Row]
    fixed: int | None

    def __init__(
        self, index_for: Callable[[str, str], IndexMap], effect: Row, gem: Row | None = None
    ) -> None:
        def read(table: str, column: str, owner: Row | None, level: str) -> dict[int, Row]:
            if owner is None:
                return {}
            rows = lookup_rows(index_for(table, column), owner)
            return level_axis(rows, level)

        xp = record_field(gem, "ItemExperienceType") if gem is not None else None
        self.timing = read("GrantedEffectsPerLevel.dat64", "GrantedEffect", effect, "Level")
        self.primary = read(
            "GrantedEffectStatSetsPerLevel.dat64",
            "StatSet",
            record_field(effect, "StatSet"),
            "GemLevel",
        )
        self.experience = read(
            "ItemExperiencePerLevel.dat64", "ItemExperienceType", xp, "ItemCurrentLevel"
        )
        self.fixed = None
        if xp is not None and not bool_field(effect, "IsSupport"):
            single = single_gem_level(xp, self.experience, self.timing, self.primary)
            if single:
                self.fixed = single.number
                self.primary = {single.number: single.stats}

    def projection(self) -> list[SkillLevel]:
        levels = [self.fixed] if self.fixed else legacy_level_keys(self.primary)
        return [_skill_level(n, self.timing.get(n), self.primary[n]) for n in levels]


def hidden_stat_set(stat_set: Row) -> bool:
    """Hidden is a client label ID, independent of the localized display text.

    Returns:
        True when the stat set carries the Hidden label ID.
    """
    label = record_field(stat_set, "Label")
    return label is not None and game_id(label) == "Hidden"


def level_values(stat_set: Row, levels: Sequence[Row | None]) -> list[dict[str, StatNumber]]:
    base = stat_values(stat_set)
    return [_at_level(base, row).values if row is not None else base.values for row in levels]


def stat_values(row: Row) -> StatValues:
    values: dict[str, StatNumber] = {
        game_id(stat): 1 for stat in record_list_field(row, "ImplicitStats")
    }
    implicit = tuple(values)
    tags: list[str] = []
    constant_stats = record_list_field(row, "ConstantStats")
    constant_values = _values_list(field(row, "ConstantStatsValues"))
    for stat, amount in zip(constant_stats, constant_values, strict=False):
        if isinstance(amount, (int, float)):
            key = game_id(stat)
            tags.append(key)
            values[key] = values.get(key, 0) + amount
    return StatValues(tuple(dict.fromkeys((*tags, *implicit))), values)


def _at_level(base: StatValues, row: Row) -> StatValues:
    values = base.values.copy()
    tags: list[str] = []
    for keys, amounts in (
        ("FloatStats", "BaseResolvedValues"),
        ("AdditionalStats", "AdditionalStatsValues"),
    ):
        stats = record_list_field(row, keys)
        values_list = _values_list(field(row, amounts))
        for stat, amount in zip(stats, values_list, strict=False):
            if isinstance(amount, (int, float)):
                key = game_id(stat)
                tags.append(key)
                values[key] = values.get(key, 0) + amount
    return StatValues(tuple(key for key in tags if values[key]), values)


def section_values(
    stat_set: Row,
    levels: Sequence[Row | None],
    inherited: Sequence[Mapping[str, StatNumber]],
) -> tuple[list[str], dict[str, StatInput]]:
    """Get locally changed tags and values including any inherited companion stats.

    Returns:
        The visible local stat tags and their final input values.
    """
    local = level_values(stat_set, levels)
    ignored = {game_id(stat) for stat in record_list_field(stat_set, "IgnoredStats")}
    tags = dict.fromkeys(stat for row in local for stat, amount in row.items() if amount)
    result: dict[str, StatInput] = {}
    all_stats = dict.fromkeys((*tags, *(stat for row in inherited for stat in row)))
    for stat in all_stats:
        values = [
            row.get(stat, 0) + (0 if stat in ignored else parent.get(stat, 0))
            for row, parent in zip(local, inherited, strict=True)
        ]
        if not any(values):
            continue
        start, end = values[0], values[-1]
        if not start and not end:
            # A stat can be exclusive to middle levels. Don't lose its text.
            start = end = next(value for value in values if value)
        result[stat] = start if start == end else StatRange(start, end)
    return [stat for stat in tags if stat in result], result


@dataclass(slots=True, init=False)
class QualityStats:
    """Only standard bonuses occupy numeric slots. Both groups supply tooltip text."""

    standard: Mapping[str, int]
    alternate: Mapping[str, int]

    def __init__(self, effect: str, row: Row) -> None:
        def read(keys: str, amounts: str) -> Mapping[str, int]:
            stats = record_slots_field(row, keys)
            values = _values_list(field(row, amounts))
            if len(stats) != len(values):
                msg = f"{effect}: {keys} has {len(stats)} entries but {amounts} has {len(values)}"
                raise ValueError(msg)
            bonuses: dict[str, int] = {}
            for i, (stat, value) in enumerate(zip(stats, values, strict=True)):
                if stat is None or type(value) is not int:
                    msg = f"{effect}: unresolved {keys}[{i}] or {amounts}[{i}]"
                    raise ValueError(msg)
                key = game_id(stat)
                if not key or key in bonuses:
                    msg = f"{effect}: empty or duplicate {keys} ID {key!r}"
                    raise ValueError(msg)
                bonuses[key] = value
            return MappingProxyType({key: value for key, value in bonuses.items() if value})

        self.standard = read("Stats", "StatsValuesPermille")
        self.alternate = read("AltStats", "AltStatValuesPermille")


def quality_lines(
    tf: TranslationFile,
    values: Mapping[str, StatNumber],
    language: str,
    *,
    companions: Mapping[str, StatInput] | None = None,
) -> list[str]:
    if not values:
        return []
    # The table stores the bonus per 1% quality in permille. The tooltip spans 0 to 20%.
    ranges: dict[str, StatInput] = {
        stat: StatRange(0, amount / 50) for stat, amount in values.items() if amount
    }
    if not ranges:
        return []
    inputs = {**(companions or {}), **ranges}
    result = tf.get_translation(list(ranges), inputs, lang=language, restriction="gem_quality")
    lines = result.lines
    # Some quality bonuses, particularly AltStats, use the normal stat text.
    covered = {stat for string in result.string_instances for stat in string.ids}
    remaining = [stat for stat in ranges if stat not in covered]
    if remaining:
        lines += tf.get_translation(remaining, inputs, lang=language).lines
    return list(dict.fromkeys(lines))


# English descriptions for effects whose quality stats lack client text.
# Scope by effect as well as stat: duration and radius describe different things
# on different skills. Values are per 1% quality in thousandths of the raw unit.
_QUALITY_UNITS = {
    ("RaiseHuskPlayer", "base_number_of_husks_allowed"): (1, "to maximum number of Husks"),
    ("ChayulaCloneBodySwapPlayer", "active_skill_base_area_of_effect_radius"): (
        10,
        "metres to Explosion radius",
    ),
    ("TriggeredSandDiskBloodGroundPlayer", "base_skill_effect_duration"): (
        1000,
        "seconds to Blood Ground duration",
    ),
}


def quality_fallback(effect: str, values: Mapping[str, int], language: str) -> list[str]:
    """Explain a known bonus only when the entire untranslated vector matches.

    Returns:
        The fallback tooltip lines, or an empty list when no fallback matches.
    """
    if language != "English" or len(values) != 1:
        return []
    stat, amount = next(iter(values.items()))
    unit = _QUALITY_UNITS.get((effect, stat))
    if not unit or amount <= 0:
        return []
    scale, label = unit
    maximum = amount * 20 / (1000 * scale)
    return [f"+(0-{maximum:g}) {label}"]
