"""Small binary fixtures for offline exports through the public CLI."""

import struct

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.game.source.builds import DEFAULT_CACHE_POE1


@pytest.fixture
def poe1_tables(tmp_path):
    """Populate a pinned PoE 1 cache using explicit DATC64 row layouts."""
    root = tmp_path / DEFAULT_CACHE_POE1 / "3.30.0.6"
    data = root / "Data"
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

        records = b"".join(struct.pack("<" + layout, *cells(row)) for row in rows)
        (data / f"{name}.datc64").write_bytes(struct.pack("<I", len(rows)) + records + payload)

    return root, table
