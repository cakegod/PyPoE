"""Structural checks for the non-DAT binary in Data/mat_table.dat."""

import struct

import pytest

from PyPoE.game.formats.mat_table import read_mat_table


def sample():
    pairs = struct.pack("<IIQQQQ", 2, 2, 0, 0, 1, 2**64 - 1)
    spans = struct.pack("<IQIHQIH", 2, 5, 0, 0, 2**64 - 1, 0, 2)
    return pairs + spans + struct.pack("<IHH", 2, 0, 65535)


def test_sorted_sections_preserve_unsigned_words_and_empty_spans():
    assert read_mat_table(sample()) == [
        (1, 0, 0, None, None),
        (1, 1, 2**64 - 1, None, None),
        (2, 5, None, 0, ()),
        (2, 2**64 - 1, None, 0, (0, 65535)),
    ]


def test_rejects_truncation_or_trailing_bytes():
    raw = sample()
    for size in range(len(raw)):
        with pytest.raises(ValueError, match="Truncated"):
            read_mat_table(raw[:size])
    with pytest.raises(ValueError, match="Trailing"):
        read_mat_table(raw + b"\x00")


@pytest.mark.parametrize(
    ("offset", "value", "error"),
    [
        (0, 1, "layout"),
        (24, 0, "pair keys"),
        (58, 0, "span keys"),
        (66, 1, "span"),
        (70, 1, "Unreferenced"),
        (70, 3, "Invalid"),
    ],
)
def test_rejects_invalid_structure(offset, value, error):
    raw = bytearray(sample())
    struct.pack_into("<Q" if offset == 58 else "<H", raw, offset, value)
    with pytest.raises(ValueError, match=error):
        read_mat_table(bytes(raw))
