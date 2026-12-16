"""Construct small synthetic client containers with known byte positions."""

import struct
from hashlib import sha256
from struct import pack

from PyPoE.game.storage.bundle import ENCODE_TYPES


def _archive(tree, version=2):
    """Build a small archive, preserving the on-disk order of directory entries."""
    width = 4 if version == 4 else 2

    def encode(name, value, offset):
        text = (name + "\0").encode("utf-32-le" if width == 4 else "utf-16-le")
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


def _bundle(chunks):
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


def _raw_index(entries, paths=b"paths"):
    return (
        struct.pack("<II4sII", 1, 4, b"test", 256, len(entries))
        + b"".join(
            struct.pack("<QIII", file_hash, 0, offset, size) for file_hash, offset, size in entries
        )
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, len(paths), 0)
        + _bundle([paths[i : i + 256] for i in range(0, len(paths), 256)])
    )
