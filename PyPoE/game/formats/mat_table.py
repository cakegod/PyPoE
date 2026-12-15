"""Lossless structural view of Data/mat_table.dat, not a pointer-based DAT.

The two sorted sections have different layouts. Preserve their order and
numeric keys without assuming what the keys or their payloads represent.
"""

from struct import Struct

from PyPoE.game.schemas.fields import Field, TableSpec

MAT_SPEC = TableSpec(
    [
        Field("uint", name="Section"),
        Field("ulong", name="Key"),
        Field("ulong", name="Unknown0"),
        Field("uint", name="Offset"),
        Field("ref|list|ushort", name="Words"),
    ]
)
_UINT = Struct("<I")
_PAIR = Struct("<QQ")
_SPAN = Struct("<QIH")
_WORD = Struct("<H")


def read_mat_table(raw: bytes) -> list[tuple]:
    """Require exact section boundaries, increasing keys and full word coverage."""
    offset = 0

    def number() -> int:
        nonlocal offset
        if offset + _UINT.size > len(raw):
            raise ValueError("Truncated mat_table header")
        value = _UINT.unpack_from(raw, offset)[0]
        offset += _UINT.size
        return value

    def section(record: Struct) -> memoryview:
        nonlocal offset
        count = number()
        end = offset + count * record.size
        if end > len(raw):
            raise ValueError("Truncated mat_table section")
        data = memoryview(raw)[offset:end]
        offset = end
        return data

    if number() != 2:
        raise ValueError("Unknown mat_table layout")
    pairs, spans, words = section(_PAIR), section(_SPAN), section(_WORD)
    if offset != len(raw):
        raise ValueError("Trailing mat_table bytes")

    records: list[tuple] = []
    previous = -1
    for key, value in _PAIR.iter_unpack(pairs):
        if key <= previous:
            raise ValueError("Unordered mat_table pair keys")
        records.append((1, key, value, None, None))
        previous = key

    previous = -1
    cursor = 0
    for key, start, size in _SPAN.iter_unpack(spans):
        if key <= previous:
            raise ValueError("Unordered mat_table span keys")
        if start != cursor or (start + size) * _WORD.size > len(words):
            raise ValueError("Invalid mat_table span")
        values = tuple(v for (v,) in _WORD.iter_unpack(words[start * 2 : (start + size) * 2]))
        records.append((2, key, None, start, values))
        previous = key
        cursor += size
    if cursor * _WORD.size != len(words):
        raise ValueError("Unreferenced mat_table words")
    return records
