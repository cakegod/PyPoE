import struct
lazy from pathlib import Path

from pypoe.game.storage.bundle import ENCODE_TYPES, Index
from tests.conftest import write_bytes

_MAX_BUNDLE_SIZE = 512


def bundle(data: bytes) -> bytes:
    # Oodle raw block in a single Kraken chunk. No native encoder is needed.
    raw = b"\x4c\x06" + data
    size = len(data)
    assert 0 < size <= _MAX_BUNDLE_SIZE, "The fixture uses a single raw Kraken chunk"
    return (
        struct.pack("<III", size, len(raw), 52)
        + struct.pack("<IIQQIIIIII", ENCODE_TYPES.KRAKEN, 0, size, len(raw), 1, 512, 0, 0, 0, 0)
        + struct.pack("<I", len(raw))
        + raw
    )


def pin_loose_tables(root: Path) -> None:
    """Provide an actual empty bundle index. Every lookup falls back to loose data."""
    path = root / Index.PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    records = struct.pack("<IIIQIII", 0, 0, 1, 0x07E47507B4A92E53, 0, 0, 0)
    write_bytes(path, bundle(records + bundle(b"\0")))
