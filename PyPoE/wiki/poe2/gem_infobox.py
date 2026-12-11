"""Compact, article-owned gem arguments for Module:Item and Module:Skill.

Only numeric progression and raw numeric stats use delimited rows. Wikitext,
curated values, quality and identity keep their named Item arguments.
"""

import re
from collections.abc import Mapping
from textwrap import indent

from PyPoE.wiki.wikitext import format_template

GEM_CLASSES = frozenset({"Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"})
UNCUT_GEM_CLASSES = frozenset(
    {"UncutSkillGemStackable", "UncutSupportGemStackable", "UncutReservationGemStackable"}
)
GEM_ITEM_CLASSES = GEM_CLASSES | UNCUT_GEM_CLASSES

_LEVEL = re.compile(r"level([1-9][0-9]*)(?:_(.+))?\Z")
_STAT = re.compile(r"(static|level[1-9][0-9]*)_stat([1-9][0-9]*)_id\Z")
_STAT_ID = re.compile(r"[A-Za-z0-9_.+%\-]+\Z")
_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_COLUMNS = frozenset(
    """level_requirement dexterity_requirement strength_requirement
    intelligence_requirement cost_multiplier attack_time critical_strike_chance
    damage_effectiveness stored_uses cooldown vaal_souls_requirement vaal_stored_uses
    vaal_soul_gain_prevention_time damage_multiplier attack_speed_multiplier duration
    cost_amounts mana_reservation_flat mana_reservation_percent life_reservation_flat
    life_reservation_percent spirit_reservation_flat experience""".split()
)


def compact_gem(data: Mapping[str, object]) -> dict[str, object]:
    """Pack the internal item projection without losing zero, missing fields, or raw stat order."""
    result: dict[str, object] = {"gem_format": 1}
    levels: dict[int, dict[str, str]] = {}
    columns: dict[str, None] = {}
    stats: list[str] = []
    consumed = set()
    for key, value in data.items():
        match = _LEVEL.fullmatch(key)
        if match and match[2] is None and (value is True or value == "True"):
            levels[int(match[1])] = {}
            consumed.add(key)
    if len(levels) > 200 or sorted(levels) != list(range(1, len(levels) + 1)):
        raise ValueError("Gem progression needs consecutive levels starting at 1")
    for key, value in data.items():
        if key in consumed:
            continue
        match = _LEVEL.fullmatch(key)
        if match and match[2] in _COLUMNS and (level := int(match[1])) in levels:
            column = match[2]
            text = str(value)
            pattern = _NUMBER if column != "cost_amounts" else rf"{_NUMBER}(?:,\s*{_NUMBER})*"
            if re.fullmatch(pattern, text):
                columns[column] = None
                levels[level][column] = text
                consumed.add(key)
        match = _STAT.fullmatch(key)
        if match is None or len(match[2]) > 3 or not _STAT_ID.fullmatch(str(value)):
            continue
        value_key = key.removesuffix("_id") + "_value"
        amount = str(data.get(value_key))
        if not re.fullmatch(_NUMBER, amount):
            continue
        level = match[1].removeprefix("level") if match[1] != "static" else "0"
        if level != "0" and int(level) not in levels:
            continue
        stats.append(f"{level}; {match[2]}; {value}; {amount}")
        consumed.update((key, value_key))
    result.update((key, value) for key, value in data.items() if key not in consumed)
    if levels:
        rows = ["; ".join(("level", *columns))]
        rows.extend(
            "; ".join((str(level), *(values.get(key, "") for key in columns))).rstrip()
            for level, values in sorted(levels.items())
        )
        result["gem_levels"] = "\n" + "\n".join(rows)
    if stats:
        result["gem_stats"] = "\nlevel; slot; stat; value\n" + "\n".join(stats)
    return result


def _aligned_table(value: str) -> str:
    rows = [[cell.strip() for cell in line.split(";")] for line in value.strip().splitlines()]
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    return "\n".join(
        " ; ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def format_gem_infobox(data: Mapping[str, object]) -> str:
    """Indent arguments and only the continuation blocks understood by the gem readers."""
    formatted = dict(data)
    for key, value in data.items():
        if not isinstance(value, str):
            continue
        if key in {"gem_levels", "gem_stats"}:
            formatted[key] = "\n" + indent(_aligned_table(value), " " * 8)
        elif re.fullmatch(r"skill_section[1-9]\d*_text", key):
            formatted[key] = "\n" + indent(value.lstrip("\n"), " " * 8)
    return format_template(formatted, "Item", 0, parameter_indent=4) + "\n"
