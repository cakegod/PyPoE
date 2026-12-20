"""Shared row access and comparison helpers for gem checks."""

import math
from collections.abc import Iterator, Mapping
from itertools import takewhile
from typing import TypeGuard, cast

from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.gems.comparison import normalized_field
lazy from pypoe.wiki.poe2.skill_stats import Row

_LABELS = {
    "fewer_sections_than_stat_owners": "Fewer visible sections than stat sets",
    "no_description": "Missing description",
    "repeated_section_lines": "Repeated lines across sections",
    "engraving_tier_outside_projection": "No playable level for this engraving tier",
    "unlocalized_tooltip": "Tooltip contains untranslated text",
}


def finding_label(check: str) -> str:
    return _LABELS.get(check, check.replace("_", " ").capitalize())


def _canonical(value: str, key: str) -> object:
    field = normalized_field(key, value)
    return sorted(field) if key == "gem_stats" else field


def missing_fields(data: Mapping[str, object], arguments: Mapping[str, str]) -> list[str]:
    """
    Check the actual wikitext survived formatting, including delimiters and wiki links.

    Returns:
        The computed value.
    """
    expected = {key: str(value) for key, value in data.items() if value is not None}
    changed = expected.keys() ^ arguments.keys()
    for key in expected.keys() & arguments.keys():
        value, rendered = expected[key], arguments[key]
        if value != rendered and _canonical(value, key) != _canonical(rendered, key):
            changed.add(key)
    return sorted(changed)


def numeric(value: str | None, expected: object) -> bool:
    if value is None or expected is None:
        return value is expected
    try:
        number = float(value)
        if isinstance(expected, int):
            return number == expected
        return math.isclose(number, float(str(expected)), abs_tol=1e-8, rel_tol=1e-6)
    except ValueError:
        return False


def contiguous_levels(primary: Mapping[int, Row], fixed_level: int | None = None) -> Iterator[int]:
    levels = range(1, 21) if fixed_level is None else (fixed_level,)
    return takewhile(primary.__contains__, levels)


def is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def row_get(row: Row, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    return row.get(key)


def row_raw_list(row: Row, key: str) -> list[object]:
    value = row_get(row, key)
    if not isinstance(value, list):
        return []
    return list(cast("list[object]", value))


def row_number(row: Row, key: str, default: float = 0) -> int | float:
    value = row_get(row, key)
    if isinstance(value, (int, float)):
        return value
    if value is None:
        return default
    raise TypeError(f"Expected number in {key!r}, got {type(value).__name__}")


def row_numbers(row: Row, key: str) -> list[int | float | None]:
    value = row_get(row, key)
    if not isinstance(value, list):
        return []
    result: list[int | float | None] = []
    for item in cast("list[object]", value):
        if isinstance(item, (int, float)):
            result.append(item)
        elif item is None:
            result.append(None)
        else:
            msg = f"Expected numeric list in {key!r}, got {type(item).__name__}"
            raise TypeError(msg)
    return result


def row_records(row: Row, key: str) -> list[Row]:
    return value_rows(row_get(row, key))


def value_rows(value: object) -> list[Row]:
    if isinstance(value, DatRecord) or is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(value)
    if isinstance(value, list):
        return [
            item
            for item in cast("list[object]", value)
            if isinstance(item, DatRecord) or is_mapping(item)
        ]
    return []


def row_dat_records(row: Row, key: str) -> list[DatRecord]:
    return [item for item in row_records(row, key) if isinstance(item, DatRecord)]


def row_record(row: Row, key: str) -> DatRecord | None:
    value = row_get(row, key)
    if isinstance(value, DatRecord):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    return None


def row_record_like(row: Row, key: str) -> Row | None:
    value = row_get(row, key)
    if isinstance(value, IndexResult):
        return value.only() if len(value) == 1 else None
    if isinstance(value, DatRecord) or is_mapping(value):
        return value
    return None


def row_ids(row: Row, key: str) -> list[str]:
    return [str(game_id(item)) for item in row_records(row, key)]


def row_flag(row: Row, key: str) -> bool:
    value = row_get(row, key)
    return value if isinstance(value, bool) else False


def row_int(row: Row, key: str, default: int = 0) -> int:
    value = row_get(row, key)
    if type(value) is int:
        return value
    if value is None:
        return default
    raise TypeError(f"Expected integer in {key!r}, got {type(value).__name__}")


def row_text(row: Row | None, key: str, default: str = "") -> str:
    if row is None:
        return default
    value = row_get(row, key)
    if isinstance(value, str):
        return value
    if value is None:
        return default
    raise TypeError(f"Expected text in {key!r}, got {type(value).__name__}")


def comma_fields(value: str) -> list[str]:
    return [field for part in value.split(",") if (field := part.strip())]


def add_finding(
    findings: list[dict[str, object]], severity: str, check: str, **detail: object
) -> None:
    findings.append({"severity": severity, "check": check, **detail})
