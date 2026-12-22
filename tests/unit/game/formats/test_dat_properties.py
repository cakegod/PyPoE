import struct
from contextlib import nullcontext
from typing import Literal, cast
lazy from collections.abc import Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatValue, Table
from pypoe.game.schemas.fields import Alias, Field, Specification, TableSpec
lazy from tests._native import Native

type RowPair = tuple[int, int]
type IndexPolicy = Literal[True, "lazy"]

_TABLE = "PropertyTest.dat"
_TARGET_VALUE = 0x12BB
_SPEC = Specification(
    1,
    {
        _TABLE: TableSpec(
            fields=(Field(name="Count", type="int"), Field(name="Target", type="ref|int"))
        )
    },
)


def _reader(*, x64: bool = False) -> Table:
    return Table(_TABLE, specification=_SPEC, x64=x64, use_dat_value=False)


def _table(rows: Sequence[RowPair], *, x64: bool) -> bytes:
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
@pytest.mark.shared_native
def test_dat_integer_and_pointer_round_trip(
    native: Native | None, rows: list[RowPair], x64: object
) -> None:
    assert isinstance(x64, bool)
    assert [tuple(row) for row in _reader(x64=x64).read(_table(rows, x64=x64))] == rows
    if native is not None:
        assert native("dat.read", "Count:int Target:ref|int", x64, _table(rows, x64=x64)) == [
            list(row) for row in rows
        ]


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.shared_native
def test_separator_can_overlap_numeric_values_on_both_sides(
    native: Native | None, *, x64: bool
) -> None:
    fields = [Field("ref|int", name="Target"), Field("float", name="Scale")]
    reader = Table(_TABLE, specification=Specification(1, {_TABLE: TableSpec(fields)}), x64=x64)
    # The float ends in 0xbb and the target starts with 0xbb. Neither the first
    # nor the last run of eight 0xbb bytes marks the real pointer origin.
    row = struct.pack("<Qf" if x64 else "<If", 8, -1 / 256)
    payload = struct.pack("<i", _TARGET_VALUE)
    (record,) = reader.read(struct.pack("<I", 1) + row + DAT_FILE_MAGIC_NUMBER + payload)

    assert reader.table_record_length == len(row)
    assert record["Scale"] == pytest.approx(-1 / 256)
    assert record["Target"] == _TARGET_VALUE
    if native is not None:
        assert native(
            "dat.read",
            "Target:ref|int Scale:float",
            x64,
            struct.pack("<I", 1) + row + DAT_FILE_MAGIC_NUMBER + payload,
        ) == [[_TARGET_VALUE, -1 / 256]]


@given(st.booleans(), st.integers(8, 1_000), st.integers(0, 3))
@pytest.mark.shared_native
def test_dat_rejects_out_of_range_numeric_pointer(
    native: Native | None, x64: object, offset: int, tail_size: int
) -> None:
    assert isinstance(x64, bool)
    raw = struct.pack("<Ii" + ("Q" if x64 else "I"), 1, 5, offset)
    raw += DAT_FILE_MAGIC_NUMBER + b"\x00" * tail_size
    with pytest.warns(UserWarning, match="Failed to cast"), pytest.raises(struct.error):
        assert _reader(x64=x64).read(raw) is not None
    if native is not None:
        assert "Target" in native.reject("dat.read", "Count:int Target:ref|int", x64, raw)


@given(st.integers(0, 11))
@pytest.mark.shared_native
def test_dat_rejects_truncated_empty_table(native: Native | None, cutoff: int) -> None:
    with pytest.raises((struct.error, ValueError)):
        assert _reader().read(_table([], x64=False)[:cutoff]) is not None
    if native is not None:
        assert "DAT" in native.reject(
            "dat.read", "Count:int Target:ref|int", False, _table([], x64=False)[:cutoff]
        )


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.parametrize("use_dat_value", [False, True])
@pytest.mark.shared_native
def test_string_list_uses_offsets_and_aligned_terminators(
    native: Native | None, *, x64: bool, use_dat_value: bool
) -> None:
    width, pointer = (8, "Q") if x64 else (4, "I")
    spec = Specification(1, {_TABLE: TableSpec([Field("ref|list|ref|string", name="Words")])})
    words = ["", "café", "日本語", "a"]
    strings = bytearray()
    offsets: list[int] = []
    for word in words:
        offsets.append(len(DAT_FILE_MAGIC_NUMBER) + len(words) * width + len(strings))
        strings.extend(word.encode("utf-16le") + b"\0" * 4)
    raw = (
        struct.pack("<I" + pointer * 2, 1, len(words), 8)
        + DAT_FILE_MAGIC_NUMBER
        + struct.pack("<" + pointer * len(words), *offsets)
        + strings
    )
    table = Table(_TABLE, specification=spec, x64=x64, use_dat_value=use_dat_value)
    (row,) = table.read(raw)
    assert row["Words"] == words
    if use_dat_value:
        (cell,) = row
        assert isinstance(cell, DatValue)
        assert cell.data_size == len(words) * width
        assert cell.children is not None
        assert [child.data_start_offset for child in cell.children] == offsets
    if native is not None:
        assert native("dat.strings", "Words:ref|list|ref|string", x64, raw) == [
            words,
            len(words) * width,
            offsets,
        ]


@pytest.mark.shared_native
def test_unterminated_string_fails_and_releases_raw_bytes(native: Native | None) -> None:
    spec = Specification(1, {_TABLE: TableSpec([Field("ref|string", name="Description")])})
    reader = Table(_TABLE, specification=spec)
    raw = struct.pack("<II", 1, 8) + DAT_FILE_MAGIC_NUMBER + b"a\0\0\0\0"
    with (
        pytest.warns(UserWarning, match="Description"),
        pytest.raises(ValueError, match="Unterminated"),
    ):
        assert reader.read(raw) is not None
    assert cast("object", vars(reader)["_file_raw"]) == b""
    if native is not None:
        assert "Unterminated" in native.reject("dat.read", "Description:ref|string", False, raw)


@pytest.mark.shared_native
def test_invalid_cast_names_the_table_and_column(native: Native | None) -> None:
    spec = Specification(1, {_TABLE: TableSpec([Field("invalid", name="Level")])})
    with pytest.raises(ValueError, match=r"PropertyTest\.dat\.Level.*invalid"):
        assert Table(_TABLE, specification=spec) is not None
    if native is not None:
        error = native.reject("dat.read", "Level:invalid", False, b"", _TABLE)
        assert "PropertyTest.dat.Level" in error
        assert "invalid" in error


@pytest.mark.ported("readers.goose")
def test_alias_and_field_share_an_index_until_the_next_read() -> None:
    fields = [Field("int", name="Value")]
    spec = Specification(1, {_TABLE: TableSpec(fields, [Alias("Score", "Value")])})
    table = Table(_TABLE, specification=spec, use_dat_value=False)
    assert table.read(struct.pack("<Iii", 2, 5, 5) + DAT_FILE_MAGIC_NUMBER) is not None
    table.build_index("Score")
    assert table.index["Score"] is table.index["Value"]
    assert table.index["Score"][5] == table.table_data
    assert table.read(struct.pack("<Ii", 1, 7) + DAT_FILE_MAGIC_NUMBER) is not None
    table.ensure_index("Value")
    assert set(table.index["Score"]) == {7}


@pytest.mark.parametrize("policy", [True, "lazy"])
@pytest.mark.shared_native
def test_list_index_returns_each_matching_row_once_without_changing_the_list(
    native: Native | None,
    policy: IndexPolicy,
) -> None:
    field = Field("ref|list|uint", name="Values", unique=True)
    spec = Specification(1, {_TABLE: TableSpec([field])})
    table = Table(
        _TABLE,
        specification=spec,
        x64=True,
        use_dat_value=False,
        auto_build_index=policy,
        defer_cells=policy == "lazy",
    )
    # A key may occur twice in one row or belong to two genuinely different rows.
    rows = struct.pack("<I6Q", 3, 4, 8, 0, 0, 3, 24)
    values = struct.pack("<7I", 17, 0, 17, 0, 17, 42, 42)
    assert table.read(rows + DAT_FILE_MAGIC_NUMBER + values) is not None
    table.build_index()

    index = table.index["Values"]
    assert list(index) == [17, 0, 42]
    assert index[0].only() is table[0]
    assert index[42].only() is table[2]
    assert [row.rowid for row in index[17]] == [0, 2]
    with pytest.raises(KeyError, match="2 matches"):
        assert index[17].only() is not None
    assert [row["Values"] for row in table] == [[17, 0, 17, 0], [], [17, 42, 42]]
    if native is not None:
        assert native(
            "dat.index",
            "Values:ref|list|uint",
            True,
            rows + DAT_FILE_MAGIC_NUMBER + values,
            "Values",
        ) == [[17, [0, 2]], [0, [0]], [42, [2]]]


@pytest.mark.parametrize("padded", [False, True])
@given(
    x64=st.booleans(),
    numbers=st.lists(
        st.one_of(
            st.sampled_from([0, 0xFEFEFEFE, 0xFFFFFFFF, 0xFEFEFEFEFEFEFEFE]),
            st.integers(0, 2**64 - 1),
        ),
        max_size=32,
    ),
    excess=st.sampled_from([0, 1, 0xFFFFFFFF]),
)
@pytest.mark.shared_native
def test_list_count_padding_and_nulls_agree_in_every_reader(
    native: Native | None,
    *,
    padded: bool,
    x64: bool,
    numbers: list[int],
    excess: int,
) -> None:
    word = "Q" if x64 else "I"
    kind = "ref|list|ref|out" if padded else "ref|list|uint"
    spec = Specification(2, {_TABLE: TableSpec([Field(kind, name="Values")])})
    if not (padded and x64):
        numbers = [n & 0xFFFFFFFF for n in numbers]
    count = min(len(numbers) + excess, 0xFFFFFFFF)
    header = struct.pack("<I" + word * 2, 1, count, 8)
    # Nonzero padding must never turn into a second row ID.
    data = (
        b"".join(struct.pack("<" + word * 2, n, 123) for n in numbers)
        if padded
        else struct.pack(f"<{len(numbers)}I", *numbers)
    )
    raw = header + DAT_FILE_MAGIC_NUMBER + data
    expected = [None if n in {0xFEFEFEFE, 0xFFFFFFFF, 0xFEFEFEFEFEFEFEFE} else n for n in numbers]
    for wrapped in (False, True):
        for deferred in (False, True):
            table = Table(
                _TABLE, specification=spec, x64=x64, use_dat_value=wrapped, defer_cells=deferred
            )
            if count == len(numbers):
                table.load(raw)
                assert list(table.iter_values()) == [[expected]]
                assert table.read(raw)[0]["Values"] == expected
            else:
                with (
                    nullcontext()
                    if deferred
                    else pytest.warns(UserWarning, match="Failed to cast Values"),
                    pytest.raises(struct.error, match="Truncated list Values"),
                ):
                    table.read(raw)[0]["Values"]
    if native is not None:
        if count == len(numbers):
            assert native("dat.read", "Values:" + kind, x64, raw) == [[expected]]
        else:
            assert "Truncated list Values" in native.reject("dat.read", "Values:" + kind, x64, raw)
