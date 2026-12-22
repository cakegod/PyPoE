"""Ordered projections from client tables to wiki fields and Lua rows."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from operator import itemgetter
from typing import TYPE_CHECKING, TypeGuard

from pypoe.wiki.game_id import GameIdSource, game_id

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pypoe.game.formats.dat import DatRecord, IndexResult, RelationalReader

name_of = itemgetter("Name")
text_of = itemgetter("Text")


def joined_ids(rows: Iterable[GameIdSource]) -> str:
    return ", ".join(map(game_id, rows))


def add_stat_ranges(
    fields: dict[str, object], stats: Iterable[str], values: Iterable[tuple[int, int]]
) -> None:
    for slot, (stat, (low, high)) in enumerate(zip(stats, values, strict=True), 1):
        fields[f"stat{slot}_id"] = stat
        fields[f"stat{slot}_min"] = low
        fields[f"stat{slot}_max"] = high


def add_weights(
    fields: dict[str, object], kind: str, tags: Iterable[GameIdSource], values: Iterable[int]
) -> None:
    for slot, (tag, value) in enumerate(zip(tags, values, strict=False), 1):
        fields[f"{kind}_weight{slot}_tag"] = game_id(tag)
        fields[f"{kind}_weight{slot}_value"] = value


def present(value: object) -> bool:
    return value is not None


def positive(value: float) -> bool:
    return value > 0


def is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def is_object_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    return isinstance(value, tuple)


MAX_AREA_LEVEL = 100


def _below_100(value: object) -> bool:
    return isinstance(value, (int, float)) and value < MAX_AREA_LEVEL


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _loading_screen(value: object) -> object:
    if _is_sequence(value) and value:
        first: object = value[0]
        if isinstance(first, str):
            return first.replace("Art/Textures/Interface/LoadingImages/", "").replace(".dds", "")
    return value


def _lua_present(value: object) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value))


@dataclass(frozen=True, slots=True)
class Column:
    """Read one field, test the raw value, then format it for the output."""

    source: str
    target: str
    format: Callable[..., object] | None = None
    when: Callable[..., object] | None = None


ColumnMap = tuple[Column, ...]


def copied(*names: str, when: Callable[..., object] | None = None) -> ColumnMap:
    """Copy client fields in order, e.g. MonsterLevel to monster_level.

    Returns:
        The computed value."""
    return tuple(
        Column(name, re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower(), when=when)
        for name in names
    )


AREA_LEVEL = (
    Column("Id", "id"),
    Column("Name", "name", when=bool),
    Column("Act", "act"),
    Column("AreaLevel", "area_level", when=positive),
    Column("MaxLevel", "level_restriction_max", when=_below_100),
)
LOADING_SCREEN = Column(
    "LoadingScreens",
    "loading_screen",
    _loading_screen,
    when=bool,
)
AREA_FLAGS = (
    *copied("IsMapArea", "IsUniqueMapArea", when=bool),
    Column("IsTown", "is_town_area", when=bool),
    Column("IsHideout", "is_hideout_area", when=bool),
)


def project(
    row: DatRecord | IndexResult | Mapping[str, object],
    columns: Iterable[Column],
    *,
    required: bool = False,
    accept: Callable[[str, object], bool] | None = None,
) -> dict[str, object]:
    """Offer raw values (None for missing columns) to the caller before formatting.

    Returns:
        The computed value.

    Raises:
        KeyError: Raised for invalid or unsupported input."""
    result: dict[str, object] = {}
    for column in columns:
        try:
            value = row[column.source]
        except KeyError:
            # A patch can drop a column. Failures resolving a known key still matter.
            names = row.keys()
            if required or column.source in names:
                raise
            if accept:
                accepted = accept(column.target, None)
                del accepted
            continue
        if accept and not accept(column.target, value):
            continue
        if column.when is None or column.when(value):
            result[column.target] = column.format(value) if column.format else value
    return result


def lua_column(source: str, target: str, formatter: Callable[..., object] | None = None) -> Column:
    """The sparse Lua tables omit empty strings and missing values but keep zero.

    Returns:
        The computed value."""
    return Column(source, target, formatter, when=_lua_present)


def merge_rows(
    reader: RelationalReader | Mapping[str, Iterable[Mapping[str, object]]],
    tables: Mapping[str, ColumnMap],
    *,
    level: str | None = None,
    required: bool = False,
) -> list[dict[str, object]]:
    """Join scaling tables by client level. Boss rows can start 65 levels earlier.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    rows: dict[int, dict[str, object]] = {}
    for name, columns in tables.items():
        seen: set[int] = set()
        for index, row in enumerate(reader[name]):
            key = row[level] if level else index
            if not isinstance(key, int) or key in seen:
                raise ValueError(f"{name} row {index}: missing or duplicate {level} {key!r}")
            seen.add(key)
            fields = rows.setdefault(key, {"level": key} if level else {})
            fields.update(project(row, columns, required=required))
    return [rows[k] for k in sorted(rows)]
