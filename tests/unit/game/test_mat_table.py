"""Structural checks for the non-DAT binary in Data/mat_table.dat."""

import struct

import pytest

from pypoe.game.formats.mat_table import read_mat_table

_SPAN_KEYS_OFFSET = 58


def sample() -> bytes:
    pairs = struct.pack("<IIQQQQ", 2, 2, 0, 0, 1, 2**64 - 1)
    spans = struct.pack("<IQIHQIH", 2, 5, 0, 0, 2**64 - 1, 0, 2)
    return pairs + spans + struct.pack("<IHH", 2, 0, 65535)


@pytest.mark.ported("mat_table.goose")
def test_sorted_sections_preserve_unsigned_words_and_empty_spans() -> None:
    assert read_mat_table(sample()) == [
        (1, 0, 0, None, None),
        (1, 1, 2**64 - 1, None, None),
        (2, 5, None, 0, ()),
        (2, 2**64 - 1, None, 0, (0, 65535)),
    ]


@pytest.mark.ported("mat_table.goose")
def test_rejects_truncation_or_trailing_bytes() -> None:
    raw = sample()
    for size in range(len(raw)):
        with pytest.raises(ValueError, match="Truncated"):
            assert read_mat_table(raw[:size]) is not None
    with pytest.raises(ValueError, match="Trailing"):
        assert read_mat_table(raw + b"\x00") is not None


@pytest.mark.parametrize(
    ("offset", "value", "error"),
    [
        (0, 1, "layout"),
        (24, 0, "pair keys"),
        (_SPAN_KEYS_OFFSET, 0, "span keys"),
        (66, 1, "span"),
        (70, 1, "Unreferenced"),
        (70, 3, "Invalid"),
    ],
)
@pytest.mark.ported("mat_table.goose")
def test_rejects_invalid_structure(offset: int, value: int, error: str) -> None:
    raw = bytearray(sample())
    struct.pack_into("<Q" if offset == _SPAN_KEYS_OFFSET else "<H", raw, offset, value)
    with pytest.raises(ValueError, match=error):
        assert read_mat_table(bytes(raw)) is not None


@pytest.mark.ported("mat_table.goose")
def test_mixed_spans_match_individually_decoded_words() -> None:
    sizes = [1, 0, 7, 65535, 2]
    spans = bytearray()
    words = bytearray()
    expected: list[tuple[int, int, int | None, int | None, tuple[int, ...] | None]] = []
    for key, size in enumerate(sizes):
        start = len(words) // 2
        spans.extend(struct.pack("<QIH", key, start, size))
        chunk = bytes(range(256)) * (size // 128 + 1)
        words.extend(chunk[: size * 2])
        values = tuple(n for (n,) in struct.iter_unpack("<H", chunk[: size * 2]))
        expected.append((2, key, None, start, values))
    raw = struct.pack("<III", 2, 0, len(sizes)) + spans + struct.pack("<I", len(words) // 2) + words
    assert read_mat_table(raw) == expected
