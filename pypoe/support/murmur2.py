"""MurmurHash2 Python Implementation

A pure python implementation of the MurmurHash2 algorithm by Austin Appleby.
See also: https://code.google.com/p/smhasher/wiki/MurmurHash
"""

from struct import iter_unpack


def murmur2_64a(data: bytes | bytearray | memoryview, seed: int = 0x1337B33F) -> int:
    """Hash little-endian 64-bit words and one optional partial word.

    Returns:
        The computed value.
    """
    m = 0xC6A4A7935BD1E995
    mask = 0xFFFFFFFFFFFFFFFF
    raw = bytes(data)
    h = (seed ^ (m * len(raw))) & mask
    end = len(raw) - len(raw) % 8
    for (raw_word,) in iter_unpack("<Q", raw[:end]):
        word: int = (raw_word * m) & mask
        word ^= word >> 47
        word = (word * m) & mask
        h = ((h ^ word) * m) & mask

    # Even an all-zero tail requires one mix.
    if end < len(raw):
        h = ((h ^ int.from_bytes(raw[end:], "little")) * m) & mask
    h ^= h >> 47
    h = (h * m) & mask
    return h ^ (h >> 47)
