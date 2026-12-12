"""Ordered projections from client tables to wiki fields and Lua rows."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from operator import itemgetter

from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.wiki.game_id import GameIdSource, game_id

name_of = itemgetter("Name")
text_of = itemgetter("Text")


def joined_ids(rows: Iterable[GameIdSource]) -> str:
    return ", ".join(map(game_id, rows))


def present(value: object) -> bool:
    return value is not None


def positive(value: int | float) -> bool:
    return value > 0


@dataclass(frozen=True, slots=True)
class Column:
    """Read one field, test the raw value, then format it for the output."""

    source: str
    target: str
    format: Callable[..., object] | None = None
    when: Callable[..., object] | None = None


ColumnMap = tuple[Column, ...]


def project(
    row: DatRecord | IndexResult | Mapping[str, object],
    columns: Iterable[Column],
    *,
    required: bool = False,
) -> dict[str, object]:
    """Preserve declaration order, including multiple uses of one source column."""
    result = {}
    for column in columns:
        try:
            value = row[column.source]
        except KeyError:
            # A patch can drop a column. Failures resolving a known key still matter.
            names = row.keys()
            if required or column.source in names:
                raise
            continue
        if column.when is None or column.when(value):
            result[column.target] = column.format(value) if column.format else value
    return result


def lua_column(source: str, target: str, format: Callable[..., object] | None = None) -> Column:
    """The sparse Lua tables omit empty strings and missing values but keep zero."""
    return Column(source, target, format, when=lambda value: value is not None and value != "")


def merge_rows(
    reader: RelationalReader, tables: Mapping[str, ColumnMap], *, required: bool = False
) -> list[dict[str, object]]:
    """Lua scaling tables share an ordinal level axis and can have different lengths."""
    rows: list[dict[str, object]] = []
    for name, columns in tables.items():
        for index, row in enumerate(reader[name]):
            if index == len(rows):
                rows.append({})
            rows[index].update(project(row, columns, required=required))
    return rows
