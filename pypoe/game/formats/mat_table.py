"""Lossless structural view of Data/mat_table.dat, not a pointer-based DAT.

The two sorted sections have different layouts. Preserve their order and
numeric keys without assuming what the keys or their payloads represent.
"""

from dataclasses import dataclass
from struct import Struct, unpack_from
lazy from collections.abc import Iterator

from pypoe.game.schemas.fields import Field, TableSpec


@dataclass(frozen=True, slots=True)
class MatPair:
    key: int
    value: int

    def cells(self) -> tuple[int, int, int, None, None]:
        return (1, self.key, self.value, None, None)


@dataclass(frozen=True, slots=True)
class MatSpan:
    key: int
    offset: int
    words: tuple[int, ...]

    def cells(self) -> tuple[int, int, None, int, tuple[int, ...]]:
        return (2, self.key, None, self.offset, self.words)


type MatRecord = MatPair | MatSpan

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
    return list(iter_mat_table(raw))


def _sections(raw: bytes) -> tuple[memoryview, memoryview, memoryview]:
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
    return pairs, spans, words


def iter_mat_table(raw: bytes) -> Iterator[MatRecord]:
    pairs, spans, words = _sections(raw)
    previous = -1
    pairs_iter: Iterator[tuple[int, int]] = _PAIR.iter_unpack(pairs)
    for key, value in pairs_iter:
        if key <= previous:
            raise ValueError("Unordered mat_table pair keys")
        yield MatPair(key, value)
        previous = key

    previous = -1
    cursor = 0
    spans_iter: Iterator[tuple[int, int, int]] = _SPAN.iter_unpack(spans)
    for key, start, size in spans_iter:
        if key <= previous:
            raise ValueError("Unordered mat_table span keys")
        if start != cursor or (start + size) * _WORD.size > len(words):
            raise ValueError("Invalid mat_table span")
        values: tuple[int, ...] = unpack_from(f"<{size}H", words, start * _WORD.size)
        yield MatSpan(key, start, values)
        previous = key
        cursor += size
    if cursor * _WORD.size != len(words):
        raise ValueError("Unreferenced mat_table words")
