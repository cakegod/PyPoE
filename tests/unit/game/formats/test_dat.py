"""DAT decoding, indexing and relation resolution."""

import gc
import operator
import struct
import weakref
from collections.abc import Callable, Iterable
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from typing import Literal, TypedDict, Unpack, cast

import pytest

from pypoe.game.constants import poe1 as constants
from pypoe.game.formats import dat
from pypoe.game.formats.identity import Language
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.errors import SpecificationError, SpecificationWarning
from pypoe.game.schemas.fields import Alias, Field, Specification, TableSpec, VirtualField, Zip
lazy from tests._native import Native

test_data: list[tuple[str, str, int]] = [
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
_POINTER_OFFSET = 8
_CHAIN_VALUE = 0x1337
_SECOND_MOD_DOMAIN = 2
_LAST_ROW_INDEX = 2
_MISSING_KEY = 99
_MISSING_ROW_KEY = 999
_DEFERRED_LEVEL = 42
_UNKNOWN0 = -23
_RAW_OFFSET_VALUE = 2
_MISSING_DEFAULT = 42
_LATE_KEY_VALUE = 20
_UPDATED_VALUE = 123
_ROW_VALUES = (10, 20, 30)
_TEN = 10


@pytest.fixture(scope="module")
def testspec_dat_file() -> bytes:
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
        + struct.pack("<3I", chain_offset + 4, chain_offset + 8, _CHAIN_VALUE)
    )


@pytest.fixture(scope="module")
def rr_temp_dir(tmp_path_factory: pytest.TempPathFactory) -> str:
    directory = tmp_path_factory.mktemp("rrtest") / "Data"
    directory.mkdir()
    tables = {
        "Main.dat": [(0, 1, 0, 0, 10, 1), (1, 2, 1, 1, 20, 2), (2, 3, 3, 0xFEFEFEFE, 30, 3)],
        "Other.dat": [(10,), (20,), (30,)],
    }
    for name, rows in tables.items():
        data = b"".join(struct.pack(f"<{len(row)}I", *row) for row in rows)
        assert (directory / name).write_bytes(
            struct.pack("<I", len(rows)) + data + dat.DAT_FILE_MAGIC_NUMBER
        ) is not None
    return str(directory.parent)


class _ReaderOptions(TypedDict, total=False):
    wrapped: bool
    auto_index: bool | Literal["lazy"]
    defer_cells: bool
    defer_relations: bool
    raise_error_on_missing_relation: bool
    relation_columns: dat.RelationColumns | None
    language: Language | None


def _reader(root: str | Path, **options: Unpack[_ReaderOptions]) -> dat.RelationalReader:
    main = TableSpec(
        [
            Field("int", name="ForeignKey", key="Other.dat"),
            Field("int", name="ForeignKeyOffset", key="Other.dat", key_offset=1),
            Field("int", name="ForeignKeyMismatch"),
            Field("int", name="ForeignKeyNone", key="Other.dat"),
            Field("int", name="ForeignKeyCellValue", key="Other.dat", key_id="Value"),
            Field("int", name="ConstTest", enum="MOD_DOMAIN"),
        ]
    )
    other = TableSpec([Field("int", name="Value", unique=True)])
    return dat.RelationalReader(
        path_or_file_system=root if isinstance(root, str) else str(root),
        specification=Specification(1, {"Main.dat": main, "Other.dat": other}),
        read_options={
            "use_dat_value": options.get("wrapped", False),
            "auto_build_index": options.get("auto_index", False),
            "defer_cells": options.get("defer_cells", False),
        },
        defer_relations=options.get("defer_relations", False),
        raise_error_on_missing_relation=options.get("raise_error_on_missing_relation", False),
        relation_columns=options.get("relation_columns"),
        language=options.get("language"),
    )


@pytest.fixture
def rr_instance(rr_temp_dir: str) -> dat.RelationalReader:
    return _reader(rr_temp_dir)


@pytest.mark.shared_native
def test_repeated_table_reads_skip_unavailable_localized_paths(
    native: Native | None, rr_temp_dir: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = _reader(rr_temp_dir, language=Language("French"))
    other = reader["Other.dat"]

    def unexpected(path: str) -> None:
        pytest.fail(f"Repeated file lookup for {path}")

    monkeypatch.setattr(reader.file_system, "get_file", unexpected)
    assert reader["Other.dat"] is other
    if native is not None:
        assert native("dat.cache", str(rr_temp_dir), "French", ["Other.dat", "Other.dat"]) == [
            1,
            True,
        ]


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.shared_native
def test_lists_keep_later_fields_aligned_and_empty_values_independent(
    native: Native | None,
    *,
    wrapped: bool,
    deferred: bool,
) -> None:
    spec = TableSpec(
        [
            Field("ref|list|int", name="Empty"),
            Field("uint", name="Number"),
            Field("ref|list|uint", name="Values"),
            Field("uint", name="Missing"),
            Field("ref|string", name="Label"),
        ]
    )
    row = struct.pack("<7I", 0, 0xFFFFFFFF, 17, 2, 8, 0xFFFFFFFF, 16)
    values = struct.pack("<II", 37, 0xFFFFFFFF)
    label = "Test".encode("utf-16-le") + bytes(4)
    raw = struct.pack("<I", 2) + row * 2 + dat.DAT_FILE_MAGIC_NUMBER + values + label
    reader = dat.DatFile("Test.dat", Specification(1, {"Test.dat": spec})).read(
        raw, use_dat_value=wrapped, defer_cells=deferred
    )
    first, second = reader.table_data
    assert [first[key] for key in spec.fields] == [[], 17, [37, None], None, "Test"]
    empty = first["Empty"]
    assert isinstance(empty, list)
    cast("list[object]", empty).append(1)
    assert second["Empty"] == []
    if native is not None:
        assert (
            native(
                "dat.read",
                "Empty:ref|list|int Number:uint Values:ref|list|uint Missing:uint Label:ref|string",
                False,
                raw,
            )
            == [[[], 17, [37, None], None, "Test"]] * 2
        )


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.shared_native
def test_shared_strings_are_decoded_once_per_read(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
    *,
    x64: bool,
) -> None:
    spec = TableSpec([Field("ref|string", name="Label")])
    table = dat.Table(
        "Test.dat", specification=Specification(1, {"Test.dat": spec}), use_dat_value=False, x64=x64
    )
    decode = cast("Callable[[int], tuple[str, int]]", _private_attribute(table, "_read_string"))
    reads: list[int] = []

    def track(offset: int) -> tuple[str, int]:
        reads.append(offset)
        return decode(offset)

    monkeypatch.setattr(table, "_read_string", track)
    pointers = struct.pack("<IQQ" if x64 else "<III", 2, 8, 8)
    labels = ("First", "", "次")
    for label in labels:
        raw = pointers + dat.DAT_FILE_MAGIC_NUMBER + label.encode("utf-16-le") + bytes(4)
        assert [row["Label"] for row in table.read(raw)] == [label, label]
    assert len(reads) == len(labels)
    if native is not None:
        inputs = [
            pointers + dat.DAT_FILE_MAGIC_NUMBER + label.encode("utf-16-le") + bytes(4)
            for label in labels
        ]
        assert native("dat.shared_text", "Label:ref|string", x64, inputs) == [
            [[label, label], 1] for label in labels
        ]


def _pointer(value: dat.DatCell, size: int = 4) -> dat.DatValue:
    cell = dat.DatValue(8, offset=0, size=4)
    cell.target = dat.DatValue(value, offset=8, size=size, parent=cell)
    return cell


def _list(*values: dat.DatCell) -> dat.DatValue:
    cell = dat.DatValue((len(values), 8), offset=0, size=8)
    cell.target = [
        dat.DatValue(value, offset=8 + 4 * i, size=4, parent=cell) for i, value in enumerate(values)
    ]
    return cell


def _only(value: object) -> object:
    assert isinstance(value, dat.IndexResult)
    return value.only()


def _private_attribute(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _cell_input(value: object) -> object:
    """Preserve the wrapper and target structure for the native comparison."""
    if not isinstance(value, dat.DatValue):
        return value
    if value.is_list:
        assert value.children is not None
        return {"list": [_cell_input(child) for child in value.children]}
    if value.is_pointer:
        return {"pointer": _cell_input(value.child)}
    return {"scalar": value.value}


def _assert_scalar(cell: dat.DatValue) -> None:
    for attribute in ("data_size", "data_start_offset", "data_end_offset"):
        with pytest.raises(TypeError):
            getattr(cell, attribute)
    assert not cell.is_list
    assert not cell.is_pointer
    assert cell.is_parsed is not isinstance(cell.value, bytes)


@pytest.mark.parametrize("value", [5, b"\x00\x00"])
@pytest.mark.shared_native
def test_scalar(native: Native | None, value: int | bytes) -> None:
    cell = dat.DatValue(value)
    assert cell.get_value() == value
    _assert_scalar(cell)
    if native is not None:
        assert native("dat.metadata", _cell_input(cell), isinstance(value, bytes), 0, 0) == [
            value if isinstance(value, int) else "AAA=",
            False,
            False,
            isinstance(value, int),
            None,
            [],
        ]


@pytest.mark.parametrize(
    ("cell", "value", "size"),
    [
        (_pointer("test", 12), "test", 12),
        (_list(1, 2, 3), [1, 2, 3], 12),
        (_list(), [], 0),
    ],
)
@pytest.mark.shared_native
def test_pointer_metadata(
    native: Native | None, cell: dat.DatValue, value: object, size: int
) -> None:
    assert cell.get_value() == value
    assert cell.data_size == size
    assert cell.data_start_offset == _POINTER_OFFSET
    assert cell.data_end_offset == 8 + size
    assert cell.is_parsed
    assert cell.is_pointer is not isinstance(value, list)
    assert cell.is_list is isinstance(value, list)
    children = cell.children if cell.is_list else [cell.child]
    assert children is not None
    for child in children:
        assert child is not None
        assert child.parent is cell
        _assert_scalar(child)
    if native is not None:
        assert native(
            "dat.metadata", _cell_input(cell), False, 8, size if isinstance(value, str) else 4
        ) == [
            value,
            not isinstance(value, list),
            isinstance(value, list),
            True,
            [8, 8 + size, size],
            [[8 + i * 4, True] for i in range(len(children))],
        ]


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
@pytest.mark.shared_native
def test_comparison_dereferences_values(
    native: Native | None,
    left: object,
    right: object,
    compare: Callable[[object, object], bool],
    *,
    expected: bool,
) -> None:
    assert compare(left, right) is expected
    if native is not None:
        assert (
            native("dat.compare", _cell_input(left), _cell_input(right), compare.__name__)
            == expected
        )


def _assert_comparison(first: object, second: object, *, equal: bool) -> None:
    for left, right in ((first, second), (second, first)):
        assert (left == right) is equal
        assert (left != right) is (not equal)


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.ported("readers.goose")
def test_record_identity_is_independent_of_loaded_cells(
    rr_temp_dir: str, *, deferred: bool
) -> None:
    reader = _reader(rr_temp_dir, defer_cells=deferred, defer_relations=deferred)
    first, second = reader["Other.dat"][:2]
    same = _reader(rr_temp_dir, defer_cells=not deferred)["Other.dat"][0]
    # Compare before any deferred value is read, and again after indexing.
    _assert_comparison(first, second, equal=False)
    _assert_comparison(first, same, equal=True)

    main = reader["Main.dat"]
    missing = main[-1]["ForeignKeyNone"]
    lookup = main[0]["ForeignKeyCellValue"]
    assert missing is None
    assert main[0]["ForeignKey"] is first
    assert first.rowid == 0
    _assert_comparison(first, main[0], equal=False)
    _assert_comparison(first, second, equal=False)
    _assert_comparison(first, same, equal=True)
    _assert_comparison(first, lookup, equal=True)
    assert isinstance(lookup, dat.IndexResult)
    assert lookup.only() is first
    assert lookup[:] == [first]
    assert list(first) == first[:]
    assert hash(first) == hash(lookup) == hash(same)
    _assert_comparison(second, lookup, equal=False)
    _assert_comparison(lookup, [first], equal=True)
    for unrelated in (missing, 0, "10", [10], object()):
        _assert_comparison(first, unrelated, equal=False)
        _assert_comparison(lookup, unrelated, equal=False)


@pytest.mark.ported("readers.goose")
def test_non_singleton_index_results_compare_as_lists_but_not_as_records() -> None:
    spec = TableSpec([Field("int", name="Value")])
    raw = struct.pack("<Iii", 2, 7, 7) + dat.DAT_FILE_MAGIC_NUMBER
    table = dat.DatFile("Test.dat", Specification(1, {"Test.dat": spec})).read(raw)
    table.build_index("Value")
    index = table.index["Value"]
    first, second = table
    _assert_comparison(first, second, equal=False)
    for result, rows in ((index[0], []), (index[7], [first, second])):
        _assert_comparison(result, rows, equal=True)
        _assert_comparison(result, [first], equal=False)
        for compare in (operator.eq, operator.ne):
            for left, right in ((result, first), (first, result)):
                with pytest.raises(KeyError, match=f"{len(rows)} matches"):
                    compare(left, right)


@pytest.mark.ported("readers.goose")
def test_ensure_index_does_not_rebuild_an_existing_index(rr_instance: dat.RelationalReader) -> None:
    table = rr_instance["Other.dat"]
    table.ensure_index("Value")
    first = table.index["Value"]

    table.ensure_index("Value")

    assert table.index["Value"] is first


@pytest.mark.ported("readers.goose")
def test_build_index_can_still_rebuild(rr_instance: dat.RelationalReader) -> None:
    table = rr_instance["Other.dat"]
    table.build_index("Value")
    first = table.index["Value"]

    table.build_index("Value")

    assert table.index["Value"] is not first


@pytest.mark.parametrize("use_dat_value", [False, True])
@pytest.mark.shared_native
def test_dat_file(native: Native | None, testspec_dat_file: bytes, *, use_dat_value: bool) -> None:
    types = [name for name, _, _ in test_data] + ["ref|string", "ref|list|int", "ref|ref|ref|int"]
    table = TableSpec([Field(kind, name=kind) for kind in types])
    df = dat.DatFile("TestSpec.dat", Specification(1, {"TestSpec.dat": table}))
    (row,) = df.read(testspec_dat_file, use_dat_value=use_dat_value)

    assert df.reader is not None
    assert cast("object", vars(df.reader)["_file_raw"]) == b""
    for name, _, value in test_data:
        assert row[name] == value
    assert row["ref|string"] == test_str
    assert row["ref|list|int"] == [*test_list[:2], None]
    assert row["ref|ref|ref|int"] == _CHAIN_VALUE
    if native is not None:
        assert native(
            "dat.read", " ".join(f"{kind}:{kind}" for kind in types), False, testspec_dat_file
        ) == [
            [*[value for _, _, value in test_data], test_str, [*test_list[:2], None], _CHAIN_VALUE]
        ]


Errors = SpecificationError.ERRORS


@pytest.mark.parametrize(
    ("field", "error"),
    [
        (Field("int", key="Absent.dat"), Errors.INVALID_FOREIGN_KEY_FILE),
        (Field("int", key="Main.dat", key_id="Absent"), Errors.INVALID_FOREIGN_KEY_ID),
        (Field("int", key="Main.dat", enum="MOD_DOMAIN"), Errors.INVALID_ARGUMENT_COMBINATION),
        (Field("int", key_id="Key"), Errors.INVALID_ARGUMENT_COMBINATION),
        (Field("int", key_offset=1), Errors.INVALID_ARGUMENT_COMBINATION),
        (
            Field("int", key="Main.dat", key_id="Key", key_offset=1),
            Errors.INVALID_ARGUMENT_COMBINATION,
        ),
        (Field("bool", enum="MOD_DOMAIN"), Errors.INVALID_ARGUMENT_COMBINATION),
        (Field("int", key="Main.dat", key_offset=True), Errors.INVALID_ARGUMENT_COMBINATION),
        (Field("int", enum="BAD_ENUM"), Errors.INVALID_ENUM_NAME),
        (Field("int", enum="MOD_MAX_STATS"), Errors.INVALID_ENUM_NAME),
    ],
)
@pytest.mark.shared_native
def test_invalid_field(native: Native | None, field: Field, error: str) -> None:
    field = replace(field, name="Key")
    with pytest.raises(SpecificationError) as exc:
        Specification(1, {"Main.dat": TableSpec([field])}).validate()
    assert exc.value.code == error
    if native is not None:
        assert str(error) in native.reject(
            "schema.field", field.type, field.key, field.key_id, field.key_offset, field.enum
        )


@pytest.mark.parametrize(
    ("virtual", "error"),
    [
        (VirtualField("Empty", []), Errors.VIRTUAL_KEY_EMPTY),
        (Alias("Id", "Id"), Errors.VIRTUAL_KEY_DUPLICATE),
        (Alias("Copy", "Absent"), Errors.VIRTUAL_KEY_INVALID_KEY),
        (Zip("Pairs", ["Id"]), Errors.VIRTUAL_KEY_INVALID_DATA_TYPE),
    ],
)
@pytest.mark.shared_native
def test_invalid_virtual_field(native: Native | None, virtual: VirtualField, error: str) -> None:
    table = TableSpec([Field("int", name="Id")], [virtual])
    with pytest.raises(SpecificationError) as exc:
        Specification(1, {"Main.dat": table}).validate()
    assert exc.value.code == error
    if native is not None:
        assert str(error) in native.reject(
            "schema.virtual",
            [["Id", "int"]],
            [[type(virtual).__name__, virtual.name, virtual.fields]],
        )


@pytest.mark.shared_native
def test_local_schema_validates_by_default(native: Native | None, tmp_path: Path) -> None:
    module = tmp_path / "schema.py"
    assert (
        module.write_text(
            "from pypoe.game.schemas.fields import Field, Specification, TableSpec\ntable = TableSpec([Field('int', name='Missing', key='Absent.dat')])\nspecification = Specification(1, {'Main.dat': table})\n",
            encoding="utf-8",
        )
        is not None
    )
    with pytest.raises(SpecificationError) as exc:
        assert load(module) is not None
    assert exc.value.code == Errors.INVALID_FOREIGN_KEY_FILE
    assert "Main.dat" in load(module, validate=False)
    if native is not None:
        inputs = {"Main.dat": [["int", "Missing", "Absent.dat"]]}
        assert "Absent.dat" in native.reject("dat.validate", inputs, True)
        assert native("dat.validate", inputs, False) == ["Main.dat"]


@pytest.mark.shared_native
def test_runtime_missing_specification(native: Native | None, testspec_dat_file: bytes) -> None:
    with pytest.raises(SpecificationError) as exc:
        assert dat.DatFile("TestSpec.dat", specification=None).read(testspec_dat_file) is not None
    assert exc.value.code == Errors.RUNTIME_MISSING_SPECIFICATION
    if native is not None:
        assert "specification" in native.reject("dat.read", None, False, b"", "TestSpec.dat")


@pytest.mark.shared_native
def test_runtime_rowsize_mismatch(native: Native | None, rr_temp_dir: str) -> None:
    table = TableSpec([Field("int", name=str(index)) for index in range(7)])
    df = dat.DatFile("Main.dat", Specification(1, {"Main.dat": table}))
    with pytest.raises(SpecificationError) as exc:
        assert df.read(str(Path(rr_temp_dir) / "Data/Main.dat")) is not None
    assert exc.value.code == Errors.RUNTIME_ROWSIZE_MISMATCH
    if native is not None:
        assert "row size" in native.reject(
            "dat.read",
            " ".join(f"{i}:int" for i in range(7)),
            False,
            (Path(rr_temp_dir) / "Data/Main.dat").read_bytes(),
        )


@pytest.mark.shared_native
def test_reading_only_a_prefix_requires_explicit_opt_in(
    native: Native | None, rr_temp_dir: str
) -> None:
    table = TableSpec([Field("int", name="One")])
    df = dat.DatFile("Main.dat", Specification(1, {"Main.dat": table}))
    path = str(Path(rr_temp_dir) / "Data/Main.dat")
    with pytest.raises(SpecificationError) as exc:
        assert df.read(path) is not None
    assert exc.value.code == Errors.RUNTIME_ROWSIZE_MISMATCH
    assert [row["One"] for row in df.read(path, allow_trailing_columns=True)] == [0, 1, 2]
    if native is not None:
        assert "row size" in native.reject("dat.read", "One:int", False, path.read_bytes())
        assert native("dat.prefix", "One:int", False, path.read_bytes()) == [[0], [1], [2]]


@pytest.mark.parametrize(
    "case",
    [
        (2, "ForeignKeyMismatch", None, 0),  # Row 3 is beyond the end.
        (0, "ForeignKey", "Value", 0),  # No target has Value=0.
        (0, "ForeignKey", None, 1),  # A zero key cannot address a one-based table.
    ],
)
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.ported("readers.goose")
def test_missing_foreign_key(
    rr_temp_dir: str,
    case: tuple[int, str, str | None, int],
    *,
    deferred: bool,
) -> None:
    row, column, key_id, offset = case
    rr = _reader(rr_temp_dir, raise_error_on_missing_relation=True, defer_relations=deferred)
    fields = dict(rr.specification["Main.dat"].fields)
    fields[column] = replace(fields[column], key="Other.dat", key_id=key_id, key_offset=offset)
    rr.specification["Main.dat"] = TableSpec(list(fields.values()))
    for name in ("Main.dat", "Main.dat", "Data/Main.dat"):
        with pytest.raises(SpecificationError) as exc:
            assert bool(rr[name][row][column])
        assert exc.value.code == Errors.RUNTIME_MISSING_FOREIGN_KEY
    if deferred:
        with pytest.raises(SpecificationError):
            assert rr["Main.dat"][row].get(column) is not None


@pytest.mark.shared_native
def test_failed_cycle_does_not_cache_back_references(native: Native | None, tmp_path: Path) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    assert (data / "A.dat").write_bytes(
        struct.pack("<III", 1, 0, 1) + dat.DAT_FILE_MAGIC_NUMBER
    ) is not None
    for name in ("B.dat", "Stable.dat"):
        assert (data / name).write_bytes(
            struct.pack("<II", 1, 0) + dat.DAT_FILE_MAGIC_NUMBER
        ) is not None

    late = Field("int", name="Late", key="B.dat")
    spec = Specification(
        1,
        {
            "A.dat": TableSpec([Field("int", name="First", key="B.dat"), late]),
            "B.dat": TableSpec([Field("int", name="Back", key="A.dat")]),
            "Stable.dat": TableSpec([Field("int", name="Value")]),
        },
    )
    rr = dat.RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, raise_error_on_missing_relation=True
    )
    stable = rr["Stable.dat"]
    # B finishes before A's second key fails, but B points back to the unfinished A.
    with pytest.raises(SpecificationError) as exc:
        assert rr.get_file("Data/A.dat") is not None
    assert exc.value.code == Errors.RUNTIME_MISSING_FOREIGN_KEY
    with pytest.raises(SpecificationError) as exc:
        assert bool(rr["B.dat"])
    assert exc.value.code == Errors.RUNTIME_MISSING_FOREIGN_KEY
    assert set(rr.open_files) == {"Data/Stable.dat"}
    assert rr["Stable.dat"] is rr.get_file("Data/Stable.dat").reader is stable

    spec["A.dat"] = TableSpec([spec["A.dat"].fields["First"], replace(late, key_offset=1)])
    a, b = rr["A.dat"][0], rr["B.dat"][0]
    assert a["First"] is a["Late"] is b
    assert b["Back"] is a
    if native is not None:
        assert native(
            "dat.load",
            str(tmp_path),
            {"Stable": [], "A": [["B", 0], ["B", 0]], "B": [["A", 0]]},
            [["Stable"], ["A"], ["B"], ["offset", "A", 1, 1], ["A"], ["B"]],
        ) == [["Stable"], ["Stable"], ["Stable"], ["Stable", "A", "B"], True]


@pytest.mark.shared_native
def test_failed_load_restores_a_missing_alias_filled_by_a_nested_read(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    zero = struct.pack("<II", 1, 0) + dat.DAT_FILE_MAGIC_NUMBER
    assert (data / "Warm.dat").write_bytes(zero) is not None
    assert (data / "A.dat").write_bytes(
        struct.pack("<II", 1, 1) + dat.DAT_FILE_MAGIC_NUMBER
    ) is not None
    assert (data / "Tail.dat").write_bytes(zero) is not None
    spec = Specification(
        1,
        {
            "Warm.dat": TableSpec([Field("int", name="Maybe", key="B.dat")]),
            "B.dat": TableSpec([Field("int", name="Back", key="A.dat")]),
            "A.dat": TableSpec([Field("int", name="Later", key="Tail.dat")]),
            "Tail.dat": TableSpec([Field("int", name="Value")]),
        },
    )
    rr = dat.RelationalReader(path_or_file_system=str(tmp_path), specification=spec)
    with pytest.warns(SpecificationWarning, match="Missing table B"):
        assert bool(rr["Warm.dat"])

    assert (data / "B.dat").write_bytes(zero) is not None
    read = rr.file_system.get_file

    def read_with_back_reference(path: str) -> bytes:
        if path == "Data/Tail.dat":
            assert bool(rr["B.dat"])
        return read(path)

    monkeypatch.setattr(rr.file_system, "get_file", read_with_back_reference)
    rr.raise_error_on_missing_relation = True
    with pytest.raises(SpecificationError) as exc:
        assert bool(rr["A.dat"])
    assert exc.value.code == Errors.RUNTIME_MISSING_FOREIGN_KEY

    assert (data / "A.dat").write_bytes(zero) is not None
    a, b = rr["A.dat"], rr["B.dat"]
    assert a[0]["Later"] is rr["Tail.dat"][0]
    assert b[0]["Back"] is a[0]
    assert rr.get_file("Data/B.dat").reader is b
    if native is not None:
        assert native(
            "dat.load",
            str(tmp_path),
            {"Warm": [["B", 0]], "A": [["Tail", 0]], "B": [["A", 0]], "Tail": []},
            [
                ["hide", "B"],
                ["Warm"],
                ["restore", "B"],
                ["nested", "Tail", "B"],
                ["A", 1],
                ["A", 0],
                ["B"],
            ],
        ) == [["Warm"], ["Warm"], ["Warm", "A", "Tail", "B"], True]


@pytest.mark.ported("readers.goose")
def test_non_unique_key_index_is_built_when_needed(rr_temp_dir: str) -> None:
    rr = _reader(rr_temp_dir, auto_index=True)
    rr.specification["Other.dat"] = TableSpec([Field("int", name="Value")])
    assert _only(rr["Main.dat"][0]["ForeignKeyCellValue"]) is rr["Other.dat"][0]


@pytest.mark.ported("readers.goose")
def test_missing_foreign_key_warns_without_adding_empty_index_entries(rr_temp_dir: str) -> None:
    rr = _reader(rr_temp_dir)
    fields = dict(rr.specification["Main.dat"].fields)
    fields["ForeignKey"] = replace(fields["ForeignKey"], key_id="Value")
    rr.specification["Main.dat"] = TableSpec(list(fields.values()))
    with pytest.warns(SpecificationWarning, match="No row"):
        assert rr["Main.dat"][0]["ForeignKey"] is None
    assert set(rr["Other.dat"].index["Value"]) == {10, 20, 30}


@pytest.mark.parametrize("wrapped", [True, False])
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("defer_cells", [False, True])
@pytest.mark.ported("readers.goose")
def test_relations_and_enums(
    rr_temp_dir: str,
    *,
    wrapped: bool,
    deferred: bool,
    defer_cells: bool,
) -> None:
    rr = _reader(rr_temp_dir, wrapped=wrapped, defer_relations=deferred, defer_cells=defer_cells)
    main = rr["Main.dat"]
    assert main is rr.get_file("Data/Main.dat").reader
    for i, row in enumerate(main):
        target = rr["Other.dat"][i]
        assert row["ForeignKey"] is target
        assert row["ForeignKeyOffset"] is target
        assert row["ForeignKeyNone"] is (None if i == _LAST_ROW_INDEX else target)
        assert _only(row["ForeignKeyCellValue"]) is target
        assert row["ConstTest"] is constants.ModDomain(i + 1)


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.ported("readers.goose")
def test_named_enum_relations(rr_temp_dir: str, *, wrapped: bool, deferred: bool) -> None:
    rr = _reader(rr_temp_dir, wrapped=wrapped, defer_relations=deferred)
    fields = dict(rr.specification["Main.dat"].fields)
    fields["ConstTest"] = Field("int", name="ConstTest", enum="ATTRIBUTES")
    rr.specification["Main.dat"] = TableSpec(list(fields.values()))
    assert rr["Main.dat"][0]["ConstTest"] is constants.ATTRIBUTES.STRENGTH
    assert constants.ATTRIBUTES.STRENGTH.abbr_lower == "str"
    assert constants.CardAnimatedEffects(3).name_lower == "redeemer"
    assert constants.RARITY(2).colour == "yellow"


@pytest.mark.ported("readers.goose")
def test_relational_reader_can_skip_unused_foreign_keys(rr_temp_dir: str) -> None:
    raw = _reader(rr_temp_dir, relation_columns={})
    assert raw["Main.dat"][1]["ForeignKey"] == 1
    assert "Data/Other.dat" not in raw.open_files

    projected = _reader(rr_temp_dir, relation_columns={"Main.dat": ("ForeignKey",)})
    row = projected["Main.dat"][1]
    assert row["ForeignKey"] is projected["Other.dat"][1]
    assert row["ForeignKeyOffset"] == _RAW_OFFSET_VALUE


@pytest.mark.ported("readers.goose")
def test_partial_scan_keeps_unvisited_rows_sparse(rr_temp_dir: str) -> None:
    table = _reader(rr_temp_dir, defer_cells=True)["Other.dat"]
    rows = iter(table)
    assert vars(table)["_rows"] is None
    assert next(rows) is table[0]
    assert cast("list[object]", vars(table)["_rows"])[1:] == [None, None]
    assert list(rows) == table.table_data[1:]


def _copy_row(row: dat.DatRecord) -> list[dat.DatCell]:
    return list(row)


def _reversed_row(row: dat.DatRecord) -> list[dat.DatCell]:
    return list(reversed(row))


def _contains_ten(row: dat.DatRecord) -> bool:
    return _TEN in row


def _count_ten(row: dat.DatRecord) -> int:
    return row.count(_TEN)


def _index_ten(row: dat.DatRecord) -> int:
    return row.index(_TEN)


@pytest.mark.parametrize(
    "read",
    [_copy_row, _reversed_row, _contains_ten, _count_ten, _index_ten],
)
@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.ported("readers.goose")
def test_lazy_sequence_reads_match_eager_rows(
    rr_temp_dir: str,
    read: Callable[[dat.DatRecord], object],
    *,
    wrapped: bool,
) -> None:
    eager = _reader(rr_temp_dir, wrapped=wrapped)["Other.dat"][0]
    lazy = _reader(rr_temp_dir, wrapped=wrapped, defer_cells=True)["Other.dat"][0]
    assert read(lazy) == read(eager)


@pytest.mark.ported("readers.goose")
def test_sparse_reads_share_rows_with_slices_scans_and_reload(rr_temp_dir: str) -> None:
    rr = _reader(rr_temp_dir, defer_cells=True, auto_index="lazy", defer_relations=True)
    table = rr["Other.dat"]
    assert not table.index
    assert vars(table)["_rows"] is None
    index = table.index["Value"]
    assert list(index) == [10, 20, 30]
    assert index.get(_MISSING_KEY) is None
    assert _MISSING_KEY not in index
    assert index[_MISSING_KEY] == []
    assert _MISSING_KEY in index
    assert vars(table)["_rows"] is None
    last = index[_ROW_VALUES[-1]].only()
    assert last is table[-1]
    assert last.rowid == _LAST_ROW_INDEX
    assert last[0] == _ROW_VALUES[-1]
    assert cast("list[object]", vars(table)["_rows"])[:2] == [None, None]
    assert table[::-2] == [last, table[0]]
    assert cast("list[object]", vars(table)["_rows"])[1] is None
    with pytest.raises(IndexError):
        assert bool(table[-4])
    assert table.table_data[-1] is last is table[2]
    assert table.read(bytes(4) + dat.DAT_FILE_MAGIC_NUMBER) == []


@pytest.mark.parametrize("policy", [True, "lazy"])
@pytest.mark.parametrize("readonly", [True, False])
@pytest.mark.ported("readers.goose")
def test_deferred_cells_keep_raw_index_keys_and_resolve_on_access(
    rr_temp_dir: str,
    *,
    policy: bool | Literal["lazy"],
    readonly: bool,
) -> None:
    rr = _reader(rr_temp_dir, defer_cells=True, auto_index=policy, defer_relations=True)
    spec = rr.specification["Main.dat"]
    rr.specification["Main.dat"] = TableSpec(
        [
            Field("int", name="ForeignKey", key="Other.dat", unique=True),
            *list(spec.fields.values())[1:],
        ],
        [Alias("Target", "ForeignKey")],
    )
    table = rr["Main.dat"]
    if policy == "lazy":
        assert table[0]["Target"] is rr["Other.dat"][0]
        assert not table.index
    if readonly:
        table.ensure_readonly_relation_index("ForeignKey")
        assert table.index["ForeignKey"][1].only() is table[1]
    row = table.index["Target"][1].only()
    if policy is True:
        assert "Data/Other.dat" not in rr.open_files
    assert table.index["Target"][0].only() is table[0]
    assert row["Target"] is row[0] is rr["Other.dat"][1]
    assert row.raw("ForeignKey") == 1
    assert row.raw("ConstTest") == _SECOND_MOD_DOMAIN
    assert table.one("Target", 1) is row
    with pytest.raises(KeyError, match="No Target"):
        assert table.one("Target", _MISSING_ROW_KEY) is not None
    assert _MISSING_ROW_KEY not in table.index["Target"]
    assert row[-1] is constants.ModDomain(_SECOND_MOD_DOMAIN)
    assert row[1:4] == [row[0], 1, row[0]]
    assert list(row) == [row[key] for key in table.specification.columns_data]
    assert table.index["ForeignKey"][1].only() is row


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.shared_native
def test_hand_built_table_adds_only_supplied_rows(native: Native | None, *, deferred: bool) -> None:
    spec = Specification(1, {"Test.dat": TableSpec([Field("int", name="Value")])})
    table = dat.Table("Test.dat", specification=spec, use_dat_value=False, defer_cells=deferred)
    for _ in range(2):
        table.table_rows = len(_ROW_VALUES)
        table.table_data.extend(
            dat.DatRecord(table, i, [value]) for i, value in enumerate(_ROW_VALUES)
        )
        assert list(table.iter_values()) == [[value] for value in _ROW_VALUES]
        assert list(table) == table.table_data
        table.release_rows()
    if native is not None:
        assert (
            native("dat.append", _ROW_VALUES, deferred, 2)
            == [[[value] for value in _ROW_VALUES]] * 2
        )


@pytest.mark.ported("readers.goose")
def test_streaming_values_preserve_edits_without_filling_unread_rows() -> None:
    spec = TableSpec([Field("int", name="Value")])
    raw = struct.pack("<4i", len(_ROW_VALUES), *_ROW_VALUES) + dat.DAT_FILE_MAGIC_NUMBER
    table = dat.DatFile("Test.dat", Specification(1, {"Test.dat": spec})).read(
        raw, use_dat_value=False, defer_cells=True
    )
    assert table[:0] == []
    with pytest.raises(IndexError):
        _ = table[len(_ROW_VALUES)]
    assert list(table.iter_values()) == [[value] for value in _ROW_VALUES]
    assert vars(table)["_rows"] is None

    values = table.iter_values()
    assert next(values) == [_ROW_VALUES[0]]
    middle = table[1]
    middle[0] = _UPDATED_VALUE
    assert list(values) == [[_UPDATED_VALUE], [_ROW_VALUES[2]]]
    assert list(table.iter_values()) == [[_ROW_VALUES[0]], [_UPDATED_VALUE], [_ROW_VALUES[2]]]
    assert vars(table)["_rows"] == [None, middle, None]
    del table.table_data[-1]
    assert list(table.iter_values()) == [[_ROW_VALUES[0]], [_UPDATED_VALUE]]


@pytest.mark.ported("readers.goose")
def test_streaming_relations_match_record_iteration(rr_temp_dir: str) -> None:
    table = _reader(rr_temp_dir, defer_cells=True, defer_relations=True)["Main.dat"]
    assert list(table.iter_values()) == list(map(list, table))


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("release", [False, True])
@pytest.mark.ported("readers.goose")
def test_scans_cannot_mix_table_generations(
    rr_temp_dir: str, *, deferred: bool, wrapped: bool, release: bool
) -> None:
    table = _reader(rr_temp_dir, defer_cells=deferred, wrapped=wrapped)["Other.dat"]
    records = iter(table)
    values = table.iter_values()
    assert next(values) == list(next(records))
    if release:
        table.release_rows()
    else:
        table.load(struct.pack("<I3i", 3, 5, 6, 7) + dat.DAT_FILE_MAGIC_NUMBER)
    for scan in (records, values):
        with pytest.raises(ValueError, match=r"Other\.dat.*scan"):
            _ = next(scan)


@pytest.mark.shared_native
def test_deferred_cells_do_not_decode_unused_columns(native: Native | None) -> None:
    spec = TableSpec([Field("int", name="Level"), Field("ref|string", name="Unused")])
    raw = struct.pack("<III", 1, _DEFERRED_LEVEL, 8) + dat.DAT_FILE_MAGIC_NUMBER
    (row,) = dat.DatFile("Test.dat", Specification(1, {"Test.dat": spec})).read(
        raw, use_dat_value=False, defer_cells=True
    )
    assert row["Level"] == _DEFERRED_LEVEL
    with pytest.raises(ValueError, match="Unterminated string"):
        assert bool(row["Unused"])
    if native is not None:
        assert native("dat.column", "Level:int Unused:ref|string", False, raw, "Level") == [
            _DEFERRED_LEVEL
        ]
        assert "Unterminated string" in native.reject(
            "dat.column", "Level:int Unused:ref|string", False, raw, "Unused"
        )


@pytest.mark.parametrize("use_dat_value", [True, False])
@pytest.mark.ported("readers.goose")
def test_relational_reader_defers_foreign_keys_and_enums(
    rr_temp_dir: str,
    *,
    use_dat_value: bool,
) -> None:
    rr = _reader(rr_temp_dir, wrapped=use_dat_value, auto_index=True, defer_relations=True)
    rows = rr["Main.dat"]
    assert rows[-1]["ForeignKeyNone"] is None
    enum_index = rows.table_columns["ConstTest"]
    raw_enum = cast("list[object]", _private_attribute(rows[0], "_cells"))[enum_index]
    if use_dat_value:
        assert isinstance(raw_enum, dat.DatValue)
        raw_value: object = raw_enum.get_value()
    else:
        raw_value = raw_enum
    assert type(raw_value) is int
    assert rows[0]["ConstTest"] is constants.ModDomain(1)
    assert set(rr.open_files) == {"Data/Main.dat"}
    target = _only(rows[1]["ForeignKeyCellValue"])
    assert target is rr["Other.dat"][1]
    assert rows[1]["ForeignKey"] is target
    assert rows[1]["ForeignKeyOffset"] is target
    assert rows[1]["ForeignKey"] is target


@pytest.mark.parametrize("build", ["1.0.0.1", "1.0.0.2.8"])
@pytest.mark.shared_native
def test_affinity_stat_slots_keep_their_keys_and_adjacent_values(
    native: Native | None, build: str
) -> None:
    schema = load_for_poe2_patch(build)
    table = dat.Table("Affinities.dat", specification=schema, x64=True)
    # Seven padded foreign keys, then seven signed values, both numbered from one.
    row = struct.pack("<Q8xiQQ8x", 4, _UNKNOWN0, 8, 41)
    row += b"".join(struct.pack("<Q8x", 2**32 + i) for i in range(1, 8))
    row += struct.pack("<7i", -1, -2, -3, -4, -5, -6, -7)
    raw = struct.pack("<I", 1) + row + dat.DAT_FILE_MAGIC_NUMBER + test_str_enc
    (record,) = table.read(raw)
    assert table.cast_size == len(row)
    assert record["Unknown0"] == _UNKNOWN0
    assert record["Id"] == test_str
    for i in range(1, 8):
        name = f"Stat{i}"
        assert table.specification.fields[name].key == "Stats.dat"
        assert record[name] == 2**32 + i
        assert record[f"Unknown{i}"] == -i
    if native is not None:
        assert native("dat.schema", 2, build, "Affinities", True, raw) == [
            len(row),
            [[record[key] for key in table.specification.fields]],
            [v.key for v in table.specification.fields.values()],
        ]


@pytest.mark.shared_native
def test_poe2_visual_identity_tail_keeps_its_physical_column_numbers(native: Native | None) -> None:
    fields = load_for_poe2_patch("1.0.0.2.8")["ItemVisualIdentity.dat"].fields
    assert list(fields)[-7:] == ["Key0", *(f"Unknown{i}" for i in range(29, 35))]
    assert all(fields[f"Unknown{i}"].type == "ref|string" for i in range(29, 35))
    if native is not None:
        assert native("schema.columns", 2, "1.0.0.2.8", "ItemVisualIdentity") == [
            [key, value.type] for key, value in fields.items()
        ]


@pytest.mark.parametrize(
    "name", ["ForeignKey", "ForeignKeyOffset", "ForeignKeyNone", "ForeignKeyCellValue", "ConstTest"]
)
@pytest.mark.ported("readers.goose")
def test_readonly_grouped_relation_index_matches_resolved_rows(rr_temp_dir: str, name: str) -> None:
    rr = _reader(rr_temp_dir, defer_cells=True, defer_relations=True)
    table = rr["Main.dat"]
    table.ensure_readonly_relation_index(name)
    fast = table.index.pop(name)
    table.ensure_index(name)
    assert fast == table.index[name]


@pytest.mark.ported("readers.goose")
def test_readonly_index_loads_only_requested_rows_across_aliases(rr_temp_dir: str) -> None:
    rr = _reader(rr_temp_dir, defer_cells=True, defer_relations=True)
    spec = rr.specification["Main.dat"]
    rr.specification["Main.dat"] = TableSpec(
        list(spec.fields.values()), [Alias("Owner", "ForeignKeyOffset")]
    )
    table = rr["Main.dat"]
    target = rr["Other.dat"]
    table.ensure_readonly_relation_index("Owner")
    index = table.index["Owner"]
    assert index is table.index["ForeignKeyOffset"]
    assert list(index) == list(target)
    assert index.get(None) is None
    assert None not in index
    match = index[target[1]]
    assert len(match) == 1
    assert vars(table)["_rows"] is None
    assert match.only() is table[1]
    assert vars(table)["_rows"] == [None, match.only(), None]
    assert match["Owner"] is target[1]
    assert match.raw("Owner") == _RAW_OFFSET_VALUE
    assert index[target[1]] is match


@pytest.mark.ported("readers.goose")
def test_lazy_duplicate_keys_do_not_force_rows_or_cross_reloads(rr_temp_dir: str) -> None:
    table = _reader(rr_temp_dir, defer_cells=True, auto_index="lazy")["Other.dat"]
    table.load(struct.pack("<I3i", 3, 10, 20, 10) + dat.DAT_FILE_MAGIC_NUMBER)
    index = table.index["Value"]
    first = index[_TEN]
    second = index[_LATE_KEY_VALUE]
    with pytest.raises(KeyError, match="2 matches"):
        _ = first.only()
    assert vars(table)["_rows"] is None
    assert first[:] == [table[0], table[2]]
    assert cast("list[object]", vars(table)["_rows"])[1] is None
    table.load(struct.pack("<I2i", 2, 10, 30) + dat.DAT_FILE_MAGIC_NUMBER)
    with pytest.raises(ValueError, match="index no longer belongs"):
        _ = second.only()
    assert table.index["Value"][_TEN].only() is table[0]


@pytest.mark.ported("readers.goose")
def test_duplicate_index_decodes_only_the_requested_matches(rr_temp_dir: str) -> None:
    table = _reader(rr_temp_dir, defer_cells=True, auto_index="lazy")["Other.dat"]
    table.load(struct.pack("<I5i", 5, 10, 10, 20, 10, 10) + dat.DAT_FILE_MAGIC_NUMBER)
    matches = table.index["Value"][_TEN]
    assert matches[1:1] == []
    with pytest.raises(IndexError):
        _ = matches[len(matches)]
    assert vars(table)["_rows"] is None
    assert matches[-1] is table[4]
    slots = cast("list[object]", vars(table)["_rows"])
    assert slots == [None, None, None, None, table[4]]
    assert matches[2::-2] == [table[3], table[0]]
    assert slots == [table[0], None, None, table[3], table[4]]
    assert [row.rowid for row in matches] == [0, 1, 3, 4]


@pytest.mark.parametrize("policy", [True, "lazy"])
@pytest.mark.parametrize("release", [True, False])
@pytest.mark.ported("readers.goose")
def test_read_index_results_expire_with_their_table(
    rr_temp_dir: str, *, policy: bool | Literal["lazy"], release: bool
) -> None:
    table = _reader(rr_temp_dir, auto_index=policy, defer_cells=policy == "lazy")["Other.dat"]
    match = table.index["Value"][_TEN]
    assert match["Value"] == _TEN
    if release:
        table.release_rows()
    else:
        table.load(struct.pack("<Ii", 1, _UPDATED_VALUE) + dat.DAT_FILE_MAGIC_NUMBER)
    with pytest.raises(ValueError, match="index no longer belongs"):
        _ = match["Value"]


@pytest.mark.ported("readers.goose")
def test_reload_during_index_iteration_cannot_mix_tables(rr_temp_dir: str) -> None:
    table = _reader(rr_temp_dir, defer_cells=True, auto_index="lazy")["Other.dat"]
    table.load(struct.pack("<I3i", 3, 10, 20, 10) + dat.DAT_FILE_MAGIC_NUMBER)
    matches = iter(table.index["Value"][_TEN])
    assert next(matches) is table[0]
    assert cast("list[object]", vars(table)["_rows"])[-1] is None
    table.load(struct.pack("<I3i", 3, 10, 20, 30) + dat.DAT_FILE_MAGIC_NUMBER)
    with pytest.raises(ValueError, match="index no longer belongs"):
        _ = next(matches)


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.shared_native
def test_lazy_string_index_respects_trailing_bytes_and_shared_offsets(
    native: Native | None, *, x64: bool
) -> None:
    spec = TableSpec([Field("ubyte", name="Kind"), Field("ref|string", name="Id", unique=True)])
    layout = struct.Struct("<BQ3x" if x64 else "<BI3x")
    first = "Café".encode("utf-16-le") + bytes(4)
    start = len(dat.DAT_FILE_MAGIC_NUMBER)
    rows = b"".join(layout.pack(1, offset) for offset in (start, start + len(first), start))
    raw = struct.pack("<I", 3) + rows + dat.DAT_FILE_MAGIC_NUMBER + first + bytes(4)
    table = dat.DatFile("Test.dat", Specification(1, {"Test.dat": spec})).read(
        raw, x64=x64, defer_cells=True, auto_build_index="lazy", allow_trailing_columns=True
    )
    index = table.index["Id"]
    assert list(index) == ["Café", ""]
    assert index["Café"] == [table[0], table[2]]
    assert index[""].only() is table[1]
    if native is not None:
        assert native("dat.index", "Kind:ubyte Id:ref|string", x64, raw, "Id", True) == [
            ["Café", [0, 2]],
            ["", [1]],
        ]


@pytest.mark.shared_native
def test_readonly_index_keeps_order_across_distinct_null_markers(
    native: Native | None, tmp_path: Path
) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    raw = struct.pack("<4I", 3, 0xFEFEFEFE, 0xFFFFFFFF, 0xFEFEFEFE)
    assert (data / "Main.dat").write_bytes(raw + dat.DAT_FILE_MAGIC_NUMBER) is not None
    rr = _reader(tmp_path, defer_cells=True, defer_relations=True)
    rr.specification["Main.dat"] = TableSpec([Field("uint", name="Key", key="Other.dat")])
    table = rr["Main.dat"]
    table.ensure_readonly_relation_index("Key")
    assert [row.rowid for row in table.index["Key"][None]] == [0, 1, 2]
    if native is not None:
        assert native("dat.index", "Key:uint", False, raw + dat.DAT_FILE_MAGIC_NUMBER, "Key") == [
            [None, [0, 1, 2]]
        ]


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.ported("readers.goose")
def test_selecting_a_renamed_key_resolves_only_its_physical_source(
    rr_temp_dir: str,
    *,
    deferred: bool,
) -> None:
    rr = _reader(
        rr_temp_dir,
        defer_cells=deferred,
        defer_relations=deferred,
        relation_columns={"Main.dat": ("Old",)},
    )
    main = rr.specification["Main.dat"]
    rr.specification["Main.dat"] = TableSpec(
        list(main.fields.values()), [Alias("Old", "New"), Alias("New", "ForeignKey")]
    )
    rr.specification.validate()
    row = rr["Main.dat"][1]
    assert row["Old"] is rr["Other.dat"][1]
    assert row.get("Old") is row.get("ForeignKey") is row["Old"]
    assert row.get("Missing", _MISSING_DEFAULT) == _MISSING_DEFAULT
    assert row["ForeignKeyOffset"] == _RAW_OFFSET_VALUE
    if deferred:
        assert row.raw("Old") == 1


@pytest.mark.parametrize("lazy", [False, True])
@pytest.mark.ported("readers.goose")
def test_index_follows_a_chain_of_renamed_unique_fields(rr_temp_dir: str, *, lazy: bool) -> None:
    rr = _reader(rr_temp_dir, auto_index="lazy" if lazy else True, defer_cells=lazy)
    spec = rr.specification["Other.dat"]
    rr.specification["Other.dat"] = TableSpec(
        list(spec.fields.values()), [Alias("Old", "New"), Alias("New", "Value")]
    )
    other = rr["Other.dat"]
    assert other.index["Old"][_LATE_KEY_VALUE].only() is other[1]
    assert other.index["Old"][_LATE_KEY_VALUE].get("New") == _LATE_KEY_VALUE
    assert other.index["Old"] is other.index["New"] is other.index["Value"]


@pytest.mark.parametrize("derived", [Alias("A", "B"), VirtualField("A", ("Id", "B"))])
@pytest.mark.shared_native
def test_reject_virtual_cycles_before_row_access(
    native: Native | None, derived: VirtualField
) -> None:
    spec = TableSpec([Field("int", name="Id")], [derived, Alias("B", "A")])
    with pytest.raises(SpecificationError, match=r"Main.dat.*cycle"):
        Specification(1, {"Main.dat": spec}).validate()
    if native is not None:
        assert "cycle" in native.reject(
            "schema.virtual",
            [["Id", "int"]],
            [[type(derived).__name__, derived.name, derived.fields], ["Alias", "B", ["A"]]],
        )


@pytest.mark.shared_native
def test_zip_cannot_treat_an_alias_of_a_scalar_as_a_list(native: Native | None) -> None:
    spec = TableSpec([Field("int", name="Id")], [Zip("Pairs", ["Copy"]), Alias("Copy", "Id")])
    with pytest.raises(SpecificationError, match="must be a list"):
        Specification(1, {"Main.dat": spec}).validate()
    if native is not None:
        assert "must be a list" in native.reject(
            "schema.virtual",
            [["Id", "int"]],
            [["Zip", "Pairs", ["Copy"]], ["Alias", "Copy", ["Id"]]],
        )


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.ported("readers.goose")
def test_bad_reread_cannot_mix_previous_rows_with_new_file_metadata(
    rr_temp_dir: str,
    *,
    deferred: bool,
) -> None:
    table = _reader(rr_temp_dir, defer_cells=deferred, auto_index=True)["Other.dat"]
    assert table.table_data
    assert table.index
    with pytest.raises(ValueError, match="magic number"):
        assert table.read(struct.pack("<I", 9)) is not None
    assert table.table_data == []
    assert not table.index
    assert table.table_rows == table.file_length == table.table_record_length == 0
    assert cast("object", vars(table)["_file_raw"]) == b""


@pytest.mark.parametrize("kind", ["ref|string", "ref|int", "ref|list|int"])
@pytest.mark.parametrize("wrapped", [True, False])
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.shared_native
def test_pointer_cannot_decode_separator_bytes_as_data(
    native: Native | None,
    kind: str,
    *,
    wrapped: bool,
    deferred: bool,
) -> None:
    table = TableSpec([Field(kind, name="Test")])
    df = dat.DatFile("Test.dat", Specification(1, {"Test.dat": table}))
    cells = struct.pack("<II", 1, 4) if "list" in kind else struct.pack("<I", 4)
    raw = struct.pack("<I", 1) + cells + dat.DAT_FILE_MAGIC_NUMBER + bytes(8)
    with (
        nullcontext() if deferred else pytest.warns(UserWarning, match="Failed to cast"),
        pytest.raises(ValueError, match="overlaps the DAT separator"),
    ):
        df.read(raw, use_dat_value=wrapped, defer_cells=deferred)[0]["Test"]
    if native is not None:
        assert "overlaps the DAT separator" in native.reject("dat.read", "Test:" + kind, False, raw)


@pytest.mark.ported("readers.goose")
def test_deferred_row_cannot_read_cells_from_a_later_file(rr_temp_dir: str) -> None:
    table = _reader(rr_temp_dir, defer_cells=True)["Other.dat"]
    old = table[0]
    assert table.read(struct.pack("<Ii", 1, _UPDATED_VALUE) + dat.DAT_FILE_MAGIC_NUMBER) is not None
    assert table[0]["Value"] == _UPDATED_VALUE
    with pytest.raises(ValueError, match="no longer belongs"):
        assert old.raw("Value") is not None
    with pytest.raises(ValueError, match="no longer belongs"):
        old["Value"]


@pytest.mark.shared_native
def test_nonempty_table_requires_a_positive_row_width(native: Native | None) -> None:
    df = dat.DatFile("Test.dat", Specification(1, {"Test.dat": TableSpec()}))
    with pytest.raises(SpecificationError, match="row size"):
        assert df.read(struct.pack("<I", 1) + dat.DAT_FILE_MAGIC_NUMBER) is not None
    if native is not None:
        assert "row size" in native.reject(
            "dat.read", "", False, struct.pack("<I", 1) + dat.DAT_FILE_MAGIC_NUMBER
        )


@pytest.mark.parametrize("sizes", [(1, 2), (2, 1), (0, 1)])
@pytest.mark.shared_native
def test_zip_rejects_misaligned_inputs_before_yielding_a_partial_result(
    native: Native | None,
    sizes: tuple[int, int],
) -> None:
    fields = [Field("ref|list|int", name=name) for name in ("Keys", "Values")]
    spec = TableSpec(fields, [Zip("Pairs", ["Keys", "Values"])])
    table = dat.Table("Main.dat", specification=Specification(1, {"Main.dat": spec}))
    row = dat.DatRecord(table, 0)
    values: list[dat.DatCell] = [list(range(size)) for size in sizes]
    row.extend(values)
    with pytest.raises(ValueError, match=r"Main.dat.*row 0.*Pairs.*Keys.*Values"):
        row["Pairs"]
    if native is not None:
        error = native.reject("dat.zip", ["Keys", "Values"], values, False)
        assert all(word in error for word in ("Main.dat", "row 0", "Pairs", "Keys", "Values"))


@pytest.mark.shared_native
def test_fixed_width_scalar_group_zips_only_the_present_stats(native: Native | None) -> None:
    fields = [
        Field("ref|list|int", name="Stats"),
        Field("int", name="Stat1Value"),
        Field("int", name="Stat2Value"),
        Field("int", name="Stat3Value"),
    ]
    virtual = [
        VirtualField("StatValues", ("Stat1Value", "Stat2Value", "Stat3Value")),
        Zip("StatsZip", ("Stats", "StatValues")),
    ]
    spec = Specification(1, {"Main.dat": TableSpec(fields, virtual)})
    spec.validate()
    table = dat.Table("Main.dat", specification=spec)
    row = dat.DatRecord(table, 0)
    values: list[dat.DatCell] = [[11, 22], 5, 7, 9]
    row.extend(values)
    zip_value = row["StatsZip"]
    assert isinstance(zip_value, Iterable)
    assert list(zip_value) == [(11, 5), (22, 7)]
    empty = dat.DatRecord(table, 1)
    empty_values: list[dat.DatCell] = [[], 1, 2, 3]
    empty.extend(empty_values)
    empty_zip = empty["StatsZip"]
    assert isinstance(empty_zip, Iterable)
    assert list(empty_zip) == []
    overflow = dat.DatRecord(table, 2)
    overflow_values: list[dat.DatCell] = [[1, 2, 3, 4], 1, 2, 3]
    overflow.extend(overflow_values)
    with pytest.raises(ValueError, match=r"Main.dat.*row 2.*StatsZip.*unequal lengths"):
        overflow["StatsZip"]
    if native is not None:
        assert native("dat.zip", ["Stats", "StatValues"], [values[0], values[1:]], True) == [
            [11, 5],
            [22, 7],
        ]
        assert (
            native("dat.zip", ["Stats", "StatValues"], [empty_values[0], empty_values[1:]], True)
            == []
        )
        assert "unequal lengths" in native.reject(
            "dat.zip", ["Stats", "StatValues"], [overflow_values[0], overflow_values[1:]], True
        )


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.shared_native
def test_numeric_equality_with_an_integer_null_marker_does_not_erase_floats(
    native: Native | None,
    *,
    wrapped: bool,
    deferred: bool,
) -> None:
    spec = TableSpec(
        [
            Field("float", name="Amount"),
            Field("int", name="Missing"),
            Field("ref|list|double", name="Amounts"),
        ]
    )
    number = -0x1010102
    raw = (
        struct.pack("<IfiII", 1, number, number, 2, 8)
        + dat.DAT_FILE_MAGIC_NUMBER
        + struct.pack("<dd", number, 0xFFFFFFFF)
    )
    reader = dat.DatFile("Test.dat", Specification(1, {"Test.dat": spec})).read(
        raw, use_dat_value=wrapped, defer_cells=deferred
    )
    row = reader[0]
    assert row["Amount"] == pytest.approx(float(number))
    assert row["Missing"] is None
    assert row["Amounts"] == [float(number), 4294967295.0]
    if native is not None:
        assert native(
            "dat.read", "Amount:float Missing:int Amounts:ref|list|double", False, raw
        ) == [[float(number), None, [float(number), 4294967295.0]]]


@pytest.mark.parametrize(
    ("kind", "target", "column"),
    [
        ("bool", "int", None),
        ("ref|list|bool", "int", "Id"),
        ("double", "int", "Id"),
        ("int", "bool", "Id"),
        ("ref|string", "int", "Id"),
        ("ref|list|int", "ref|string", "Id"),
    ],
)
@pytest.mark.shared_native
def test_foreign_keys_cannot_coerce_unrelated_value_types(
    native: Native | None, tmp_path: Path, kind: str, target: str, column: str | None
) -> None:
    source = Field(kind, name="Lookup", key="Target.dat", key_id=column)
    spec = Specification(
        2,
        {
            "Source.dat": TableSpec([source]),
            "Target.dat": TableSpec([Field(target, name="Id", unique=True)]),
        },
    )
    with pytest.raises(SpecificationError, match=r"Source.dat.*Lookup"):
        spec.validate()
    data = tmp_path / "Data"
    data.mkdir()
    assert (data / "Source.dat").write_bytes(bytes(4) + dat.DAT_FILE_MAGIC_NUMBER) is not None
    reader = dat.RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, defer_relations=True
    )
    with pytest.raises(SpecificationError, match=r"Source.dat.*Lookup"):
        reader["Source.dat"]
    if native is not None:
        reason = native.reject("schema.relation", kind, target, column)
        assert "Source.dat" in reason
        assert "Lookup" in reason


@pytest.mark.ported("readers.goose")
def test_row_plan_is_shared_only_for_the_same_layout_and_pointer_width() -> None:
    def reader(schema: Specification, **options: bool) -> dat.Table:
        return dat.Table("Main.dat", specification=schema, **options)

    def layout(name: str) -> Specification:
        return Specification(2, {"Main.dat": TableSpec([Field("ref|string", name=name)])})

    spec = layout("Title")
    first = reader(spec, use_dat_value=False)
    second = reader(spec, defer_cells=True)
    first_plan = cast("object", vars(first)["_plan"])
    assert first_plan is cast("object", vars(second)["_plan"])
    assert first.table_columns is not second.table_columns
    assert first.index is not second.index
    wide = reader(spec, x64=True)
    assert cast("object", vars(wide)["_plan"]) is not first_plan
    assert (first.cast_size, wide.cast_size) == (4, 8)
    changed = reader(layout("Description"))
    assert cast("object", vars(changed)["_plan"]) is not first_plan
    assert list(changed.table_columns) == ["Description"]


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.shared_native
def test_row_plan_maps_null_positions_before_collapsing_list_pointers(
    native: Native | None, *, x64: bool
) -> None:
    fields = [
        Field("ref|list|int", name="Values"),
        Field("int", name="Missing"),
        Field("float", name="Amount"),
        Field("ref|out", name="Foreign"),
        Field("ref|list|int", name="Empty"),
        Field("uint", name="Key"),
    ]
    spec = Specification(2, {"Main.dat": TableSpec(fields)})
    word = "Q" if x64 else "I"
    null = int.from_bytes(b"\xfe" * (8 if x64 else 4), "little")
    packed = struct.pack(
        "<" + word * 2 + "if" + word * 4 + "I",
        2,
        8,
        -16843010,
        -16843010,
        null,
        0,
        0,
        0,
        0xFFFFFFFF,
    )
    raw = struct.pack("<I", 1) + packed + dat.DAT_FILE_MAGIC_NUMBER + struct.pack("<ii", -3, 0)
    for wrapped in (False, True):
        for deferred in (False, True):
            table = dat.Table(
                "Main.dat", specification=spec, x64=x64, use_dat_value=wrapped, defer_cells=deferred
            )
            row = table.read(raw)[0]
            assert [row[name] for name in table.table_columns] == [
                [-3, 0],
                None,
                -16843010.0,
                None,
                [],
                None,
            ]
    if native is not None:
        assert native("dat.read", " ".join(f"{f.name}:{f.type}" for f in fields), x64, raw) == [
            [[-3, 0], None, -16843010.0, None, [], None]
        ]


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.parametrize(
    ("kind", "code", "value"),
    [*test_data, ("float", "f", -16843010.0), ("double", "d", 4294967295.0)],
)
@pytest.mark.shared_native
def test_packed_array_matches_wrapped_decoder(
    native: Native | None, *, x64: bool, kind: str, code: str, value: float
) -> None:
    table = TableSpec([Field("ref|list|" + kind, name="Numbers")])
    spec = Specification(2, {"Main.dat": table})
    header = struct.pack("<IQQ" if x64 else "<III", 1, 3, 8)
    raw = header + dat.DAT_FILE_MAGIC_NUMBER + struct.pack("<3" + code, value, 0, value)
    for wrapped in (True, False):
        for deferred in (True, False):
            reader = dat.Table(
                "Main.dat", specification=spec, x64=x64, use_dat_value=wrapped, defer_cells=deferred
            )
            values = reader.read(raw)[0]["Numbers"]
            assert isinstance(values, list)
            assert values == [value, 0, value]
            expected_type = bool if kind == "bool" else type(value)
            assert all(type(v) is expected_type for v in values)
            with (
                nullcontext() if deferred else pytest.warns(UserWarning, match="Failed to cast"),
                pytest.raises(struct.error, match="Truncated list Numbers in Main"),
            ):
                reader.read(raw[:-1])[0]["Numbers"]
    if native is not None:
        actual = native("dat.read", "Numbers:ref|list|" + kind, x64, raw)
        sample = (
            [bool(value), False, bool(value)] if kind == "bool" else [value, type(value)(0), value]
        )
        assert repr(actual) == repr([[sample]])
        assert "Truncated list Numbers" in native.reject(
            "dat.read", "Numbers:ref|list|" + kind, x64, raw[:-1]
        )


@pytest.mark.ported("readers.goose")
def test_row_plans_survive_a_catalogue_scan_without_retaining_discarded_schemas() -> None:
    def scan() -> weakref.ref[TableSpec]:
        spec = Specification(
            2, {f"Table{i}.dat": TableSpec([Field("int", name="Value")]) for i in range(300)}
        )
        first = cast("object", vars(dat.Table("Table0.dat", specification=spec))["_plan"])
        for name in spec:
            assert dat.Table(name, specification=spec) is not None
        assert cast("object", vars(dat.Table("Table0.dat", specification=spec))["_plan"]) is first
        return weakref.ref(spec["Table0.dat"])

    reference = scan()
    assert gc.collect() is not None
    assert reference() is None
