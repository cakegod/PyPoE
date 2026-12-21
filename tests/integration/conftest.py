"""Small binary fixtures for offline exports through the public CLI."""

import struct
from typing import TYPE_CHECKING
lazy from pathlib import Path

import pytest

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.support.paths import DEFAULT_CACHE_POE1, DEFAULT_CACHE_POE2
from tests.conftest import write_bytes

if TYPE_CHECKING:
    from ._typing import PoeTables, TableValue, TableWriter

_EMPTY_STRINGS = {
    "QQ36x": (16, 24, 36, 44),  # ClientStrings
    "QQ8xiiQQiQ8x297x": (160,),  # BaseItemTypes
    "Q8xi12xQ16xQ161x": (24, 133, 194),  # CurrencyItems
}
_VALUE_ERROR = "Expected a string, list or integer"


@pytest.fixture
def poe1_tables(tmp_path: Path) -> PoeTables:
    """Populate a pinned PoE 1 cache using explicit DATC64 row layouts.

    Returns:
        The cache root and a typed table writer.
    """
    root = tmp_path / DEFAULT_CACHE_POE1 / "3.30.0.6"
    return root, _table_writer(root / "Data")


@pytest.fixture
def poe2_tables(tmp_path: Path) -> PoeTables:
    """Populate a pinned PoE 2 cache with the same binary writer.

    Returns:
        The cache root and a typed table writer.
    """
    root = tmp_path / DEFAULT_CACHE_POE2 / "1.0.0.2.8"
    return root, _table_writer(root / "Data" / "Balance")


def _row_cells(row: tuple[TableValue, ...], payload: bytearray) -> list[int]:
    cells: list[int] = []
    for value in row:
        if isinstance(value, str):
            cells.append(len(payload))
            payload.extend(value.encode("utf-16-le") + bytes(4))
        elif isinstance(value, list):
            cells.extend((len(value), len(payload)))
            for key in value:
                payload.extend(struct.pack("<Q8x", key))
        else:
            cells.append(value)
    return cells


def _write_table(
    data: Path, name: str, layout: str, rows: tuple[tuple[TableValue, ...], ...]
) -> None:
    payload = bytearray(DAT_FILE_MAGIC_NUMBER)
    empty_strings = _EMPTY_STRINGS.get(layout, ())
    records = bytearray()
    for row in rows:
        record = bytearray(struct.pack("<" + layout, *_row_cells(row, payload)))
        for offset in empty_strings:
            struct.pack_into("<Q", record, offset, len(payload))
        records.extend(record)
    if bool(empty_strings):
        payload.extend(bytes(4))
    write_bytes(data / f"{name}.datc64", struct.pack("<I", len(rows)) + records + payload)


def _table_writer(data: Path) -> TableWriter:
    data.mkdir(parents=True)

    def table(name: str, layout: str, *rows: tuple[TableValue, ...]) -> None:
        _write_table(data, name, layout, rows)

    return table
