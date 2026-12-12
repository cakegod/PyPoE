"""Compact, article-owned gem arguments for Module:Item and Module:Skill.

Repeated mechanics use delimited rows. Identity, curated fields and
free-form effect and quality descriptions keep their named Item arguments.
"""

import re
from collections.abc import Mapping
from textwrap import indent

from PyPoE.wiki.wikitext import format_template

GEM_FORMAT = 2
GEM_CLASSES = frozenset({"Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"})
UNCUT_GEM_CLASSES = frozenset(
    {"UncutSkillGemStackable", "UncutSupportGemStackable", "UncutReservationGemStackable"}
)
GEM_ITEM_CLASSES = GEM_CLASSES | UNCUT_GEM_CLASSES

_LEVEL = re.compile(r"level([1-9][0-9]*)(?:_(.+))?\Z")
_STAT = re.compile(r"(static|level[1-9][0-9]*)_stat([1-9][0-9]*)_id\Z")
_QUALITY_STAT = re.compile(r"quality_type([1-9][0-9]{0,2})_stat([1-9][0-9]{0,2})_id\Z")
_STAT_ID = re.compile(r"[A-Za-z0-9_.+%\-]+\Z")
_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_COST_TYPES = r"[A-Za-z0-9_]+(?:,[ \t]*[A-Za-z0-9_]+)*"
GEM_TABLES = frozenset(
    {"gem_levels", "gem_stats", "gem_static", "gem_quality_stats", "gem_level_text"}
)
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
    result: dict[str, object] = {"gem_format": GEM_FORMAT}
    levels: dict[int, dict[str, str]] = {}
    columns: dict[str, None] = {}
    stats: list[str] = []
    static: list[str] = []
    quality_stats: list[str] = []
    level_text: dict[int, str] = {}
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
        text = str(value)
        match = _LEVEL.fullmatch(key)
        if match and (level := int(match[1])) in levels:
            column = match[2]
            if column in _COLUMNS and column is not None and _mechanical_value(column, text):
                columns[column] = None
                levels[level][column] = text
                consumed.add(key)
            elif (
                column == "stat_text"
                and isinstance(value, str)
                and value.strip()
                and len(value.splitlines()) == 1
            ):
                level_text[level] = value
                consumed.add(key)
        if key.startswith("static_"):
            column = key.removeprefix("static_")
            if (column in _COLUMNS or column == "cost_types") and _mechanical_value(column, text):
                static.append(f"{column}; {text}")
                consumed.add(key)
        if (match := _QUALITY_STAT.fullmatch(key)) and _STAT_ID.fullmatch(text):
            value_key = key.removesuffix("_id") + "_value"
            amount = str(data.get(value_key))
            if re.fullmatch(_NUMBER, amount):
                quality_stats.append(f"{match[1]}; {match[2]}; {text}; {amount}")
                consumed.update((key, value_key))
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
    for key, header, rows in (
        ("gem_stats", "level; slot; stat; value", stats),
        ("gem_static", "field; value", static),
        ("gem_quality_stats", "type; slot; stat; value", quality_stats),
        (
            "gem_level_text",
            "level; text",
            [f"{level}; {text}" for level, text in sorted(level_text.items())],
        ),
    ):
        if rows:
            result[key] = "\n" + "\n".join((header, *rows))
    return result


def _mechanical_value(column: str, value: str) -> bool:
    if column == "cost_types":
        pattern = _COST_TYPES
    elif column == "cost_amounts":
        pattern = rf"{_NUMBER}(?:,[ \t]*{_NUMBER})*"
    else:
        pattern = _NUMBER
    return re.fullmatch(pattern, value) is not None


def gem_table_rows(key: str, block: str) -> list[list[str]]:
    """Split a known table; everything after the first semicolon is text in gem_level_text."""
    limit = 1 if key == "gem_level_text" else -1
    return [
        [cell.strip() for cell in line.split(";", limit)]
        for line in block.splitlines()
        if line.strip()
    ]


def _aligned_table(key: str, value: str) -> str:
    rows = gem_table_rows(key, value)
    if key == "gem_levels" and len(rows) > 1:
        # Long field names are a legend, not a minimum width for each number.
        header, *body = rows
        widths = [max(map(len, column)) for column in zip(*body, strict=True)]
        return "\n".join(
            [
                "; ".join(header),
                *(
                    " ; ".join(
                        cell.rjust(width) for cell, width in zip(row, widths, strict=True)
                    ).rstrip()
                    for row in body
                ),
            ]
        )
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
        if key in GEM_TABLES:
            formatted[key] = "\n" + indent(_aligned_table(key, value), " " * 8)
        elif re.fullmatch(
            r"(?:quality_type[1-9]\d*|static|level[1-9]\d*)_stat_text|stat_text", key
        ):
            # Preserve authored newlines (leading spaces can change MediaWiki markup).
            if "\n" not in value.strip():
                formatted[key] = "\n" + indent(value.strip().replace("<br>", "<br>\n"), " " * 8)
        elif re.fullmatch(r"skill_section[1-9]\d*_text", key):
            formatted[key] = "\n" + indent(value.lstrip("\n"), " " * 8)
    return format_template(formatted, "Item", 0, parameter_indent=4) + "\n"
