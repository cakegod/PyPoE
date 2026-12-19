"""Construct small synthetic client containers with known byte positions."""

import struct
from collections.abc import Mapping, Sequence
from hashlib import sha256
from struct import pack
from typing import TypeAlias

from pypoe.game.storage.bundle import ENCODE_TYPES

Tree: TypeAlias = bytes | Mapping[str, "Tree"]
IndexEntry: TypeAlias = tuple[int, int, int]
_WIDE_VERSION = 4


def make_archive(tree: Mapping[str, Tree], version: int = 2) -> bytes:
    """Build a small archive, preserving the on-disk order of directory entries.

    Returns:
        The encoded archive bytes.
    """
    width = 4 if version == _WIDE_VERSION else 2

    def encode(name: str, value: Tree, offset: int) -> bytes:
        text = (name + "\0").encode("utf-32-le" if width == _WIDE_VERSION else "utf-16-le")
        units = len(text) // width
        if isinstance(value, bytes):
            size = 44 + len(text) + len(value)
            return pack("<I4si", size, b"FILE", units) + sha256(value).digest() + text + value

        size = 48 + len(text) + 12 * len(value)
        header = pack("<I4sii32x", size, b"PDIR", units, len(value)) + text
        entries, contents = bytearray(), bytearray()
        for index, (child, data) in enumerate(value.items()):
            start = offset + size + len(contents)
            entries.extend(pack("<Iq", index, start))
            contents.extend(encode(child, data, start))
        return header + entries + contents

    root = encode("", tree, 28)
    return (
        pack("<I4siqq", 28, b"GGPK", version, 28, 28 + len(root))
        + root
        + pack("<I4sq", 16, b"FREE", 0)
    )


def make_bundle(chunks: Sequence[bytes]) -> bytes:
    size = sum(map(len, chunks))
    sizes = struct.pack(f"<{len(chunks)}I", *map(len, chunks))
    return (
        struct.pack("<III", size, size, 48 + len(sizes))
        + struct.pack(
            "<IIQQIIIIII", ENCODE_TYPES.KRAKEN, 0, size, size, len(chunks), 256, 0, 0, 0, 0
        )
        + sizes
        + b"".join(chunks)
    )


def make_raw_index(entries: Sequence[IndexEntry], paths: bytes = b"paths") -> bytes:
    return (
        struct.pack("<II4sII", 1, 4, b"test", 256, len(entries))
        + b"".join(
            struct.pack("<QIII", file_hash, 0, offset, size) for file_hash, offset, size in entries
        )
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, len(paths), 0)
        + make_bundle([paths[i : i + 256] for i in range(0, len(paths), 256)])
    )
