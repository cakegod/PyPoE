"""Tests for the DAT export file resolution."""

import struct
from dataclasses import dataclass
from typing import cast
lazy from collections.abc import Iterator
lazy from pathlib import Path

import pytest

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatCell, RelationalReader
from pypoe.game.formats.identity import Language
from pypoe.game.schemas.fields import Field, Specification, TableSpec
from pypoe.table_export.plan import DatExportError, ExportPlan, TableRequest, iter_dat_files
lazy from tests._native import Native

_FILE_LENGTH = 12
_DATA_OFFSET = 4
_VALUE = 42
_PREVIEW_LIMIT = 512
_MAX_DECODED_ROWS = 100


@dataclass(frozen=True, slots=True)
class _FormatCase:
    suffix: str
    x64: bool


@pytest.fixture
def spec() -> Specification:
    return Specification(1, {"TestSpec.dat": TableSpec(fields=(Field("int", name="Value"),))})


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    data_dir = tmp_path / "Data"
    data_dir.mkdir()
    written = (data_dir / "TestSpec.datc64").write_bytes(
        struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER
    )
    assert written > 0
    return tmp_path


@pytest.mark.parametrize("requested", ["Data/TestSpec.datc64", r"Data\TestSpec.datc64"])
@pytest.mark.shared_native
def test_export_plan_keeps_explicit_path_over_logical_name(
    native: Native | None, spec: Specification, requested: str
) -> None:
    logical_name = "TestSpec.dat"
    exact_path = "Data/TestSpec.datc64"
    names = [logical_name, requested, requested, logical_name]
    plan = ExportPlan.select(spec, names, Language("English"))
    assert plan.tables == (TableRequest(logical_name, exact_path),)
    assert plan.require_all_tables
    assert not ExportPlan.select(spec, None, Language("English")).require_all_tables
    if native is not None:
        assert native("table.select", names) == [[[logical_name, exact_path]], True]
        assert native("table.select", None) == [[], False]


@pytest.mark.shared_native
def test_read_dat_files_keeps_zero_row_table(
    native: Native | None, data_root: Path, spec: Specification
) -> None:
    plan = ExportPlan.select(spec, ["TestSpec.dat"], Language("English"))
    (table,) = iter_dat_files(plan, data_root)
    assert table.request.key == "TestSpec.dat"
    reader = table.reader
    assert reader.table_data == []
    assert reader.file_length == _FILE_LENGTH
    assert reader.data_offset == _DATA_OFFSET
    if native is not None:
        assert native("table.read", str(data_root), "TestSpec", "English") == [
            [],
            True,
            _FILE_LENGTH,
            _DATA_OFFSET,
        ]


@pytest.mark.shared_native
def test_missing_table_raises_with_candidates(
    native: Native | None, data_root: Path, spec: Specification
) -> None:
    plan = ExportPlan(
        spec,
        (TableRequest("Missing.dat", "Missing.dat"),),
        Language("English"),
        require_all_tables=True,
    )
    with pytest.raises(DatExportError) as exc:
        assert not list(iter_dat_files(plan, data_root))

    message = str(exc.value)
    assert "Data/Missing.datc64" in message
    assert str(data_root) in message
    if native is not None:
        reason = native.reject("table.read", str(data_root), "Missing", "English")
        assert "Data/Missing.datc64" in reason
        assert str(data_root) in reason


@pytest.mark.parametrize(
    "case",
    [
        _FormatCase(".dat", x64=False),
        _FormatCase(".dat64", x64=True),
        _FormatCase(".datc64", x64=True),
    ],
)
@pytest.mark.shared_native
def test_relational_reader_resolves_format_and_falls_back_to_unlocalized(
    native: Native | None, tmp_path: Path, case: _FormatCase
) -> None:
    spec = Specification(2, {"TestSpec.dat": TableSpec(fields=(Field("int", name="Value"),))})
    folder = tmp_path / "Data" / "Balance"
    folder.mkdir(parents=True)
    written = (folder / ("TestSpec" + case.suffix)).write_bytes(
        struct.pack("<Ii", 1, _VALUE) + DAT_FILE_MAGIC_NUMBER
    )
    assert written > 0
    reader = RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, language=Language("French")
    )
    assert reader["TestSpec.dat"][0]["Value"] == _VALUE
    assert reader["TestSpec.dat"].x64 is case.x64
    if native is not None:
        assert native("table.read", str(tmp_path), "TestSpec", "French") == [
            [[_VALUE]],
            case.x64,
            16,
            8,
        ]


@pytest.mark.shared_native
def test_corrupt_localized_table_is_not_silently_replaced(
    native: Native | None, tmp_path: Path, spec: Specification
) -> None:
    localized = tmp_path / "Data" / "French"
    localized.mkdir(parents=True)
    written = (localized / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + b"bad header")
    assert written > 0
    written = (localized.parent / "TestSpec.datc64").write_bytes(
        struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER
    )
    assert written > 0
    reader = RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, language=Language("French")
    )
    with pytest.raises(ValueError, match="magic number"):
        reader["TestSpec.dat64"]
    if native is not None:
        assert "magic number" in native.reject("table.read", str(tmp_path), "TestSpec", "French")


@pytest.mark.shared_native
def test_preview_only_decodes_the_visible_prefix(
    native: Native | None, data_root: Path, spec: Specification, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from pypoe.game.formats.dat import Table
    from pypoe.game.storage.filesystem import FileSystem

    size = 10_000
    raw = struct.pack(f"<{size + 1}I", size, *range(size)) + DAT_FILE_MAGIC_NUMBER
    written = (data_root / "Data/TestSpec.datc64").write_bytes(raw)
    assert written > 0
    from pypoe.export.context import DataContext
    from pypoe.game.formats.identity import Language

    source = DataContext(str(data_root), Language("English"))
    source.__dict__["specification"] = spec
    source.__dict__["file_system"] = FileSystem(root_path=str(data_root))
    visited: list[int] = []
    original = Table.iter_values

    def read(table: Table) -> Iterator[list[DatCell]]:
        for values in original(table):
            assert isinstance(values[0], int)
            visited.append(values[0])
            yield values

    monkeypatch.setattr(Table, "iter_values", read)
    from pypoe.table_export.json import preview_table

    plan = ExportPlan.select(spec, ["TestSpec"], Language("English"))
    (table,) = iter_dat_files(plan, data_root, file_system=source.file_system, defer_cells=True)
    try:
        output = preview_table(table, limit=_PREVIEW_LIMIT - 1) + "\n"
    finally:
        table.reader.release_rows()
    preview_value = cast("object", json.loads(output))
    assert isinstance(preview_value, list)
    [preview] = cast("list[object]", preview_value)
    assert isinstance(preview, dict)
    preview_map = cast("dict[str, object]", preview)
    assert len(output.encode()) <= _PREVIEW_LIMIT
    assert preview_map["preview_total"] == size
    assert 0 < len(visited) < _MAX_DECODED_ROWS
    assert visited == list(range(len(visited)))
    data = cast("list[object]", preview_map["data"])
    assert data == [[i] for i in range(len(data))]
    (full,) = iter_dat_files(plan, data_root)
    assert len(full.reader.table_data) == size
    assert full.reader[-1]["Value"] == size - 1
    if native is not None:
        info = native("table.preview", str(data_root), "TestSpec", _PREVIEW_LIMIT - 1)
        assert isinstance(info, list)
        assert info[0] == preview_map
        assert 0 < len(info[1]) < _MAX_DECODED_ROWS
        assert info[1] == list(range(len(info[1])))
        assert info[2:] == [size, size - 1]
