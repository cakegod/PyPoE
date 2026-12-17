"""Read and translate the local and inherited stats of a PoE 2 skill section."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import takewhile
from types import MappingProxyType

from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.translations import StatInput, StatNumber, StatRange, TranslationFile
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.skill_progression import SkillLevel, StatValues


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


def single_gem_level(
    experience_type: DatRecord | None,
    requirements: Mapping[int, DatRecord],
    effects: Mapping[int, DatRecord],
    primary: Mapping[int, DatRecord],
) -> SkillLevel | None:
    """A fixed gem has one *item* level, even when its skill can scale further."""
    if experience_type is None or len(requirements) != 1:
        return None
    level = next(iter(requirements))
    if not 1 <= level <= 20 or level not in effects:
        return None
    kind = game_id(experience_type)
    if kind == "GemProgressionSingleLevel" and level == 1 and 1 in primary:
        return SkillLevel(1, effects[1], primary[1])
    if kind != f"FixedLevel{level}" or set(effects) != {level}:
        return None
    if set(primary) == {level}:
        return SkillLevel(level, effects[level], primary[level])
    # Hydra has fixed level 8 timing and requirements. Its sole stat row at
    # level 1 contains no scaling data. Never borrow values from a different level.
    if set(primary) == {1} and not any(
        primary[1][key]
        for key in (
            "FloatStats",
            "AdditionalStats",
            "AdditionalFlags",
            "BaseMultiplier",
            "SpellCritChance",
            "AttackCritChance",
        )
    ):
        return SkillLevel(level, effects[level], primary[1])
    return None


def hidden_stat_set(stat_set: DatRecord) -> bool:
    """Hidden is a client label ID, independent of the localized display text."""
    label = stat_set["Label"]
    return label is not None and game_id(label) == "Hidden"


def stat_values(stat_set: DatRecord, level: DatRecord | None = None) -> dict[str, StatNumber]:
    stats = StatValues.from_set(stat_set)
    return (stats.at_level(level) if level is not None else stats).values


def section_values(
    stat_set: DatRecord,
    levels: Sequence[DatRecord | None],
    inherited: Sequence[Mapping[str, StatNumber]],
) -> tuple[list[str], dict[str, StatInput]]:
    """Get locally changed tags and values including any inherited companion stats."""
    local = [stat_values(stat_set, level) for level in levels]
    ignored = {game_id(stat) for stat in stat_set["IgnoredStats"] if stat is not None}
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


@dataclass(frozen=True, slots=True, init=False)
class QualityStats:
    """Only standard bonuses occupy numeric slots. Both groups supply tooltip text."""

    standard: Mapping[str, int]
    alternate: Mapping[str, int]

    def __init__(self, effect: str, row: DatRecord) -> None:
        def read(keys: str, amounts: str) -> Mapping[str, int]:
            stats, values = row[keys], row[amounts]
            if len(stats) != len(values):
                raise ValueError(
                    f"{effect}: {keys} has {len(stats)} entries but {amounts} has {len(values)}"
                )
            bonuses = {}
            for i, (stat, value) in enumerate(zip(stats, values, strict=True)):
                if stat is None or type(value) is not int:
                    raise ValueError(f"{effect}: unresolved {keys}[{i}] or {amounts}[{i}]")
                key = game_id(stat)
                if not key or key in bonuses:
                    raise ValueError(f"{effect}: empty or duplicate {keys} ID {key!r}")
                bonuses[key] = value
            return MappingProxyType({key: value for key, value in bonuses.items() if value})

        object.__setattr__(self, "standard", read("Stats", "StatsValuesPermille"))
        object.__setattr__(self, "alternate", read("AltStats", "AltStatValuesPermille"))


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
    """Explain a known bonus only when the entire untranslated vector matches."""
    if language != "English" or len(values) != 1:
        return []
    stat, amount = next(iter(values.items()))
    unit = _QUALITY_UNITS.get((effect, stat))
    if not unit or amount <= 0:
        return []
    scale, label = unit
    maximum = amount * 20 / (1000 * scale)
    return [f"+(0-{maximum:g}) {label}"]
