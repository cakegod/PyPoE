import struct

import pytest
from hypothesis import given
from hypothesis import strategies as st

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, Table
from PyPoE.game.schemas.fields import Field, Specification, TableSpec

_TABLE = "PropertyTest.dat"
_SPEC = Specification(
    1,
    {
        _TABLE: TableSpec(
            fields=(Field(name="Count", type="int"), Field(name="Target", type="ref|int"))
        )
    },
)


def _reader(x64=False):
    return Table(_TABLE, specification=_SPEC, x64=x64, use_dat_value=False)


def _table(rows, x64):
    pointer = "Q" if x64 else "I"
    return (
        struct.pack("<I", len(rows))
        + b"".join(
            struct.pack("<i" + pointer, count, 8 + i * 4) for i, (count, _) in enumerate(rows)
        )
        + DAT_FILE_MAGIC_NUMBER
        + b"".join(struct.pack("<i", target) for _, target in rows)
    )


_int = st.integers(-100_000, 100_000)


@given(st.lists(st.tuples(_int, _int), max_size=16), st.booleans())
def test_dat_integer_and_pointer_round_trip(rows, x64):
    assert [tuple(row) for row in _reader(x64).read(_table(rows, x64))] == rows


@given(st.booleans(), st.integers(8, 1_000), st.integers(0, 3))
def test_dat_rejects_out_of_range_numeric_pointer(x64, offset, tail_size):
    raw = struct.pack("<Ii" + ("Q" if x64 else "I"), 1, 5, offset)
    raw += DAT_FILE_MAGIC_NUMBER + b"\x00" * tail_size
    with pytest.warns(UserWarning, match="Failed to cast"), pytest.raises(struct.error):
        _reader(x64).read(raw)


@given(st.integers(0, 11))
def test_dat_rejects_truncated_empty_table(cutoff):
    with pytest.raises((struct.error, ValueError)):
        _reader().read(_table([], x64=False)[:cutoff])
