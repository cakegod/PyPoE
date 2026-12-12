"""DAT decoding, indexing and relation resolution."""

import operator
import os
import struct
from pathlib import Path

import pytest

from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats import dat
from PyPoE.game.schemas import load

spec_dir = Path(__file__).parent / "fixtures" / "specifications"

test_data = [
    ("bool", "?", 1),
    ("byte", "b", -(2**7) + 1),
    ("ubyte", "B", 2**8 - 2),
    ("short", "h", -(2**15) + 1),
    ("ushort", "H", 2**16 - 2),
    ("int", "i", -(2**31) + 1),
    ("uint", "I", 2**32 - 2),
    ("long", "q", -(2**63) + 1),
    ("ulong", "Q", 2**64 - 2),
]

test_str = "Hello world"
test_str_enc = test_str.encode("utf-16le") + b"\x00\x00\x00\x00"
test_list = [17418241, 777123, 0xFEFEFEFE]


@pytest.fixture(scope="module")
def testspec_dat_file():
    scalars = b"".join(struct.pack("<" + code, value) for _, code, value in test_data)
    numbers = struct.pack("<3I", *test_list)
    string_offset = len(dat.DAT_FILE_MAGIC_NUMBER)
    list_offset = string_offset + len(test_str_enc)
    chain_offset = list_offset + len(numbers)
    return (
        struct.pack("<I", 1)
        + scalars
        + struct.pack("<4I", string_offset, len(test_list), list_offset, chain_offset)
        + dat.DAT_FILE_MAGIC_NUMBER
        + test_str_enc
        + numbers
        + struct.pack("<3I", chain_offset + 4, chain_offset + 8, 0x1337)
    )


@pytest.fixture(scope="module")
def rr_temp_dir(tmp_path_factory):
    directory = tmp_path_factory.mktemp("rrtest") / "Data"
    directory.mkdir()
    tables = {
        "Main.dat": [(0, 1, 0, 0, 10, 1), (1, 2, 1, 1, 20, 2), (2, 3, 3, 0xFEFEFEFE, 30, 3)],
        "Other.dat": [(10,), (20,), (30,)],
    }
    for name, rows in tables.items():
        data = b"".join(struct.pack(f"<{len(row)}I", *row) for row in rows)
        (directory / name).write_bytes(
            struct.pack("<I", len(rows)) + data + dat.DAT_FILE_MAGIC_NUMBER
        )
    return str(directory.parent)


@pytest.fixture(scope="module")
def rr_instance(rr_temp_dir):
    return dat.RelationalReader(
        path_or_file_system=rr_temp_dir,
        specification=load(os.path.join(spec_dir, "rr_test.py")),
        read_options={"use_dat_value": False},
    )


@pytest.fixture
def dat_specification():
    return load(os.path.join(spec_dir, "dat_testspec.py"))


def _pointer(value, size=4):
    cell = dat.DatValue(8, offset=0, size=4)
    cell.child = dat.DatValue(value, offset=8, size=size, parent=cell)
    return cell


def _list(*values):
    cell = dat.DatValue((len(values), 8), offset=0, size=8)
    cell.children = [
        dat.DatValue(value, offset=8 + 4 * i, size=4, parent=cell) for i, value in enumerate(values)
    ]
    return cell


def _assert_scalar(cell, *, nested=False):
    for attribute in ("data_size", "data_start_offset", "data_end_offset"):
        with pytest.raises(TypeError):
            getattr(cell, attribute)
    assert cell.is_data is nested
    assert not cell.has_data
    assert not cell.is_list
    assert not cell.is_pointer
    assert cell.is_parsed is not isinstance(cell.value, bytes)


@pytest.mark.parametrize("value", [5, b"\x00\x00"])
def test_scalar(value):
    cell = dat.DatValue(value)
    assert cell.get_value() == value
    _assert_scalar(cell)


@pytest.mark.parametrize(
    ("cell", "value", "size"),
    [
        (_pointer("test", 12), "test", 12),
        (_list(1, 2, 3), [1, 2, 3], 12),
        (_list(), [], 0),
    ],
)
def test_pointer_metadata(cell, value, size):
    assert cell.get_value() == value
    assert cell.data_size == size
    assert cell.data_start_offset == 8
    assert cell.data_end_offset == 8 + size
    assert not cell.is_data
    assert cell.has_data
    assert cell.is_parsed
    assert cell.is_pointer is not isinstance(value, list)
    assert cell.is_list is isinstance(value, list)
    for child in cell.children if cell.is_list else [cell.child]:
        assert child.parent is cell
        _assert_scalar(child, nested=True)


@pytest.mark.parametrize(
    ("compare", "expected"),
    [
        (operator.lt, True),
        (operator.le, True),
        (operator.eq, False),
        (operator.ne, True),
        (operator.gt, False),
        (operator.ge, False),
    ],
)
@pytest.mark.parametrize(
    ("left", "right"),
    [
        (dat.DatValue(-42), dat.DatValue(5)),
        (dat.DatValue(5), dat.DatValue(1337)),
        (dat.DatValue(-42), 0),
        (dat.DatValue(-42), _pointer(1337)),
        (dat.DatValue("a"), dat.DatValue("z")),
        (dat.DatValue("a"), "test"),
        (dat.DatValue("a"), _pointer("test", 12)),
        (_list(1, 2, 3), _list(3, 2, 1)),
        (_list(1, 2, 3), [8]),
    ],
)
def test_comparison_dereferences_values(left, right, compare, expected):
    assert compare(left, right) is expected


def test_ensure_index_does_not_rebuild_an_existing_index(rr_instance):
    table = rr_instance["Other.dat"]
    table.ensure_index("Value")
    first = table.index["Value"]

    table.ensure_index("Value")

    assert table.index["Value"] is first


def test_build_index_can_still_rebuild(rr_instance):
    table = rr_instance["Other.dat"]
    table.build_index("Value")
    first = table.index["Value"]

    table.build_index("Value")

    assert table.index["Value"] is not first


@pytest.mark.parametrize("use_dat_value", [False, True])
def test_dat_file(testspec_dat_file, dat_specification, use_dat_value):
    df = dat.DatFile("TestSpec.dat", specification=dat_specification)
    dr = df.read(testspec_dat_file, use_dat_value=use_dat_value)

    # Rows own their cast values; the raw file bytes are not needed after read.
    assert df.reader is not None
    assert df.reader._file_raw == b""

    for row in dr:
        for test in test_data:
            assert row[test[0]] == test[2], "Value mismatch - int"
        assert row["ref|string"] == test_str, "Value mismatch - string"
        listref = row["ref|list|int"]
        assert listref[0] == test_list[0], "Value mismatch - list"
        assert listref[1] == test_list[1], "Value mismatch - list"
        assert listref[2] is None, "Value mismatch - list, special value"
        assert row["ref|ref|ref|int"] == 0x1337, "Value mismatch - nested pointers"


class TestSpecificationErrors:
    errors = (
        (
            "invalid_foreign_key_file.py",
            dat.SpecificationError.ERRORS.INVALID_FOREIGN_KEY_FILE,
        ),
        (
            "invalid_foreign_key_id.py",
            dat.SpecificationError.ERRORS.INVALID_FOREIGN_KEY_ID,
        ),
        (
            "invalid_argument_combination.py",
            dat.SpecificationError.ERRORS.INVALID_ARGUMENT_COMBINATION,
        ),
        (
            "invalid_enum_name.py",
            dat.SpecificationError.ERRORS.INVALID_ENUM_NAME,
        ),
        (
            "virtual_key_empty.py",
            dat.SpecificationError.ERRORS.VIRTUAL_KEY_EMPTY,
        ),
        (
            "virtual_key_duplicate.py",
            dat.SpecificationError.ERRORS.VIRTUAL_KEY_DUPLICATE,
        ),
        (
            "virtual_key_invalid_key.py",
            dat.SpecificationError.ERRORS.VIRTUAL_KEY_INVALID_KEY,
        ),
        (
            "virtual_key_invalid_data_type.py",
            dat.SpecificationError.ERRORS.VIRTUAL_KEY_INVALID_DATA_TYPE,
        ),
    )

    @pytest.mark.parametrize(("file_name", "error"), errors)
    def test_validation_errors(self, file_name, error):
        with pytest.raises(dat.SpecificationError) as e:
            load(os.path.join(spec_dir, file_name))
        assert e.value.code == error

    def test_runtime_missing_specification(self, testspec_dat_file):
        df = dat.DatFile("TestSpec.dat", specification=None)
        with pytest.raises(dat.SpecificationError) as e:
            df.read(testspec_dat_file)
        assert e.value.code == dat.SpecificationError.ERRORS.RUNTIME_MISSING_SPECIFICATION

    def test_runtime_rowsize_mismatch(self, rr_temp_dir):
        spec = load(os.path.join(spec_dir, "runtime_rowsize_mismatch.py"))
        df = dat.DatFile("Main.dat", specification=spec)
        with pytest.raises(dat.SpecificationError) as e:
            df.read(os.path.join(rr_temp_dir, "Data", "Main.dat"))

        assert e.value.code == dat.SpecificationError.ERRORS.RUNTIME_ROWSIZE_MISMATCH

    def test_runtime_smaller_rowsize_is_allowed(self, rr_temp_dir):
        spec = load(os.path.join(spec_dir, "runtime_smaller_rowsize.py"))
        df = dat.DatFile("Main.dat", specification=spec)
        rows = list(df.read(os.path.join(rr_temp_dir, "Data", "Main.dat")))

        assert len(rows) == 3
        assert rows[0]["One"] == 0

    foreign_key_errors = (
        "runtime_missing_foreign_key1.py",
        "runtime_missing_foreign_key2.py",
    )

    @pytest.mark.parametrize("spec_name", foreign_key_errors)
    def test_runtime_missing_foreign_key(self, rr_temp_dir, spec_name):
        rr = dat.RelationalReader(
            path_or_file_system=rr_temp_dir,
            raise_error_on_missing_relation=True,
            specification=load(os.path.join(spec_dir, spec_name)),
            read_options={"use_dat_value": False},
        )
        with pytest.raises(dat.SpecificationError) as e:
            rr.get_file("Data/Main.dat")
        assert e.value.code == dat.SpecificationError.ERRORS.RUNTIME_MISSING_FOREIGN_KEY


class TestRelationalReader:
    relations_expected = {
        "ForeignKey": [0, 1, 2],
        "ForeignKeyOffset": [0, 1, 2],
        "ForeignKeyNone": [0, 1, None],
        "ForeignKeyCellValue": [0, 1, 2],
    }

    @pytest.mark.parametrize("use_dat_value", [True, False])
    def test_relations(self, rr_temp_dir, use_dat_value):
        rr = dat.RelationalReader(
            path_or_file_system=rr_temp_dir,
            specification=load(os.path.join(spec_dir, "rr_test.py")),
            read_options={"use_dat_value": use_dat_value},
        )

        for column, values in self.relations_expected.items():
            for i, row in enumerate(rr["Main.dat"]):
                expected = values[i]
                if expected is not None:
                    expected = rr["Other.dat"][expected]
                else:
                    expected = None

                assert row[column] == expected, "Testing against expected row"

    enums_expected = {
        "ConstTest": (constants.MOD_DOMAIN(1), constants.MOD_DOMAIN(2), constants.MOD_DOMAIN(3)),
    }

    @pytest.mark.parametrize("use_dat_value", [True, False])
    def test_enums(self, rr_temp_dir, use_dat_value):
        rr = dat.RelationalReader(
            path_or_file_system=rr_temp_dir,
            specification=load(os.path.join(spec_dir, "rr_test.py")),
            read_options={"use_dat_value": use_dat_value},
        )
        for column, values in self.enums_expected.items():
            for i, row in enumerate(rr["Main.dat"]):
                assert row[column] == values[i], "Testing against expected enum"

    def test_getitem(self, rr_instance):
        assert rr_instance["Main.dat"] == rr_instance.get_file("Data/Main.dat").reader


def test_relational_reader_can_skip_unused_foreign_keys(rr_temp_dir):
    def read(relation_columns):
        return dat.RelationalReader(
            path_or_file_system=rr_temp_dir,
            specification=load(os.path.join(spec_dir, "rr_test.py")),
            read_options={"use_dat_value": False},
            relation_columns=relation_columns,
        )

    raw = read({})
    assert raw["Main.dat"][1]["ForeignKey"] == 1
    assert "Data/Other.dat" not in raw.open_files

    projected = read({"Main.dat": ("ForeignKey",)})
    row = projected["Main.dat"][1]
    assert row["ForeignKey"] is projected["Other.dat"][1]
    assert row["ForeignKeyOffset"] == 2


@pytest.mark.parametrize("use_dat_value", [True, False])
def test_relational_reader_defers_foreign_keys_and_enums(rr_temp_dir, use_dat_value):
    rr = dat.RelationalReader(
        path_or_file_system=rr_temp_dir,
        specification=load(os.path.join(spec_dir, "rr_test.py")),
        read_options={"use_dat_value": use_dat_value, "auto_build_index": True},
        defer_relations=True,
    )
    rows = rr["Main.dat"]
    assert rows[-1]["ForeignKeyNone"] is None
    enum_index = rows.table_columns["ConstTest"]["index"]
    raw_enum = list.__getitem__(rows[0], enum_index)
    assert type(raw_enum.get_value() if use_dat_value else raw_enum) is int
    assert rows[0]["ConstTest"] is constants.MOD_DOMAIN(1)
    assert set(rr.open_files) == {"Data/Main.dat"}
    target = rows[1]["ForeignKeyCellValue"].only()
    assert target is rr["Other.dat"][1]
    assert rows[1]["ForeignKey"] is target
    assert rows[1]["ForeignKeyOffset"] is target
    assert rows[1]["ForeignKey"] is target
