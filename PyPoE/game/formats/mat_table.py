"""Lossless structural view of Data/mat_table.dat, not a pointer-based DAT.

The two sorted sections have different layouts. Preserve their order and
numeric keys without assuming what the keys or their payloads represent.
"""

from struct import Struct

from PyPoE.game.schemas.fields import Field, TableSpec

MatRecord = tuple[int, int, int | None, int | None, tuple[int, ...] | None]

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
_SECTION_COUNT = 2


def read_mat_table(raw: bytes) -> list[MatRecord]:
    """Require exact section boundaries, increasing keys and full word coverage.

    Returns:
        The parsed pair and span records in source order.

    Raises:
        ValueError: The table layout, ordering, or coverage is invalid.
    """
    offset = 0

    def number() -> int:
        nonlocal offset
        if offset + _UINT.size > len(raw):
            raise ValueError("Truncated mat_table header")
        value = int.from_bytes(raw[offset : offset + _UINT.size], "little")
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

    if number() != _SECTION_COUNT:
        raise ValueError("Unknown mat_table layout")
    pairs, spans, words = section(_PAIR), section(_SPAN), section(_WORD)
    if offset != len(raw):
        raise ValueError("Trailing mat_table bytes")

    records = _read_pairs(pairs)
    records.extend(_read_spans(spans, words))
    return records


def _read_pairs(pairs: memoryview) -> list[MatRecord]:
    records: list[MatRecord] = []
    previous = -1
    for position in range(0, len(pairs), _PAIR.size):
        key = int.from_bytes(pairs[position : position + 8], "little")
        value = int.from_bytes(pairs[position + 8 : position + 16], "little")
        if key <= previous:
            raise ValueError("Unordered mat_table pair keys")
        records.append((1, key, value, None, None))
        previous = key
    return records


def _read_spans(spans: memoryview, words: memoryview) -> list[MatRecord]:
    records: list[MatRecord] = []
    previous = -1
    cursor = 0
    for position in range(0, len(spans), _SPAN.size):
        key = int.from_bytes(spans[position : position + 8], "little")
        start = int.from_bytes(spans[position + 8 : position + 12], "little")
        size = int.from_bytes(spans[position + 12 : position + 14], "little")
        if key <= previous:
            raise ValueError("Unordered mat_table span keys")
        if start != cursor or (start + size) * _WORD.size > len(words):
            raise ValueError("Invalid mat_table span")
        values = tuple(
            int.from_bytes(words[offset : offset + _WORD.size], "little")
            for offset in range(start * _WORD.size, (start + size) * _WORD.size, _WORD.size)
        )
        records.append((2, key, None, start, values))
        previous = key
        cursor += size
    if cursor * _WORD.size != len(words):
        raise ValueError("Unreferenced mat_table words")
    return records
