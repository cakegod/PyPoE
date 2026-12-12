"""Read and translate the local and inherited stats of a PoE 2 skill section."""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from itertools import takewhile
from typing import TypeAlias

from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.translations import StatNumber, StatRange, StatValue, TranslationFile
from PyPoE.wiki.game_id import game_id

StatValues: TypeAlias = dict[str, StatNumber]


def level_axis(rows: Sequence[DatRecord], column: str) -> dict[int, DatRecord]:
    """Index one owner's level rows without treating row order as the level key."""
    result: dict[int, DatRecord] = {}
    for row in rows:
        level = row[column]
        if type(level) is not int or level in result:
            raise ValueError(f"Invalid or duplicate {column} {level!r}")
        result[level] = row
    return result


def legacy_level_keys(levels: Collection[int]) -> list[int]:
    """The Item reader stops at the first missing presence flag."""
    return list(takewhile(levels.__contains__, range(1, len(levels) + 1)))


def hidden_stat_set(stat_set: DatRecord) -> bool:
    """Hidden is a client label ID, independent of the localized display text."""
    label = stat_set["Label"]
    return label is not None and game_id(label) == "Hidden"


def stat_values(stat_set: DatRecord, level: DatRecord | None = None) -> StatValues:
    """Sum a stat set's implicit, constant and level-specific contributions."""
    values: defaultdict[str, StatNumber] = defaultdict(int)
    for stat in stat_set["ImplicitStats"]:
        if stat is not None:
            # ImplicitStats is presence-only; some builds repeat the same flag.
            values[game_id(stat)] = 1
    sources = [(stat_set["ConstantStats"], stat_set["ConstantStatsValues"])]
    if level is not None:
        sources.extend(
            (
                (level["FloatStats"], level["BaseResolvedValues"]),
                (level["AdditionalStats"], level["AdditionalStatsValues"]),
            )
        )
    # Each array is paired separately: not every FloatStats slot has a value.
    for stats, amounts in sources:
        for stat, amount in zip(stats, amounts, strict=False):
            if stat is not None:
                values[game_id(stat)] += amount
    return dict(values)


def section_values(
    stat_set: DatRecord,
    levels: Sequence[DatRecord | None],
    inherited: Sequence[Mapping[str, StatNumber]],
) -> tuple[list[str], dict[str, StatValue]]:
    """Get locally changed tags and values including any inherited companion stats."""
    local = [stat_values(stat_set, level) for level in levels]
    ignored = {game_id(stat) for stat in stat_set["IgnoredStats"] if stat is not None}
    tags = dict.fromkeys(stat for row in local for stat, amount in row.items() if amount)
    result: dict[str, StatValue] = {}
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


def quality_lines(
    tf: TranslationFile, values: Mapping[str, StatNumber], language: str
) -> list[str]:
    if not values:
        return []
    # The table stores the bonus per 1% quality in permille. The tooltip spans 0 to 20%.
    ranges: dict[str, StatValue] = {
        stat: StatRange(0, amount / 50) for stat, amount in values.items() if amount
    }
    if not ranges:
        return []
    result = tf.get_translation(
        list(ranges), ranges, full_result=True, lang=language, restriction="gem_quality"
    )
    lines = result.lines
    # Some quality bonuses, particularly AltStats, use the normal stat text.
    covered = {stat for string in result.string_instances for stat in string.translation.ids}
    remaining = [stat for stat in ranges if stat not in covered]
    if remaining:
        lines += tf.get_translation(remaining, ranges, lang=language)
    return list(dict.fromkeys(lines))
