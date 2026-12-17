"""Small binary fixtures for offline exports through the public CLI."""

import struct

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.game.source.builds import DEFAULT_CACHE_POE1, DEFAULT_CACHE_POE2


@pytest.fixture
def poe1_tables(tmp_path):
    """Populate a pinned PoE 1 cache using explicit DATC64 row layouts."""
    root = tmp_path / DEFAULT_CACHE_POE1 / "3.30.0.6"
    return root, _table_writer(root / "Data")


@pytest.fixture
def poe2_tables(tmp_path):
    """Populate a pinned PoE 2 cache with the same binary writer."""
    root = tmp_path / DEFAULT_CACHE_POE2 / "1.0.0.2.8"
    return root, _table_writer(root / "Data" / "Balance")


def _table_writer(data):
    data.mkdir(parents=True)

    def table(name, layout, *rows):
        payload = bytearray(DAT_FILE_MAGIC_NUMBER)

        def cells(row):
            # Pointers are offsets from the start of the variable section.
            for value in row:
                if isinstance(value, str):
                    yield len(payload)
                    payload.extend(value.encode("utf-16-le") + bytes(4))
                elif isinstance(value, list):
                    # A foreign-key list stores count and offset, then padded row IDs.
                    yield len(value)
                    yield len(payload)
                    for key in value:
                        payload.extend(struct.pack("<Q8x", key))
                else:
                    yield value

        # Empty string columns in the padded regions still need a valid pointer.
        empty_strings = {
            "QQ36x": (16, 24, 36, 44),  # ClientStrings
            "QQ8xiiQQiQ8x297x": (160,),  # BaseItemTypes
            "Q8xi12xQ16xQ161x": (24, 133, 194),  # CurrencyItems
        }.get(layout, ())
        records = bytearray()
        for row in rows:
            record = bytearray(struct.pack("<" + layout, *cells(row)))
            for offset in empty_strings:
                struct.pack_into("<Q", record, offset, len(payload))
            records.extend(record)
        if empty_strings:
            payload.extend(bytes(4))
        (data / f"{name}.datc64").write_bytes(struct.pack("<I", len(rows)) + records + payload)

    return table
