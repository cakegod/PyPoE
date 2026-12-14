"""MurmurHash2 Python Implementation

A pure python implementation of the MurmurHash2 algorithm by Austin Appleby.
See also: https://code.google.com/p/smhasher/wiki/MurmurHash
"""


def bytes_to_long(bytes):
    if len(bytes) != 8:
        raise ValueError("MurmurHash64A requires an 8-byte block")
    return sum((b << (k * 8) for k, b in enumerate(bytes)))


# https://gist.github.com/wey-gu/5543c33987c0a5e8f7474b9b80cd36aa
def murmur2_64a(data, seed=0x1337B33F):
    import ctypes
    import struct

    m = 0xC6A4A7935BD1E995
    r = 47
    mask = 0xFFFFFFFFFFFFFFFF
    raw = bytearray(data)
    h = ctypes.c_uint64(seed).value ^ ((m * len(raw)) & mask)

    end = len(raw) - len(raw) % 8
    for offset in range(0, end, 8):
        (word,) = struct.unpack_from("<Q", raw, offset)
        word = (word * m) & mask
        word ^= word >> r
        word = (word * m) & mask
        h = ((h ^ word) * m) & mask

    # A partial word is mixed only once, even when its bytes are all zero.
    if end < len(raw):
        h ^= int.from_bytes(raw[end:], "little")
        h = (h * m) & mask

    h ^= h >> r
    h = (h * m) & mask
    return h ^ (h >> r)
