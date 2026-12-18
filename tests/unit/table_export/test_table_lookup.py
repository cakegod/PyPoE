"""Tests for the DAT export file resolution."""

import struct
from pathlib import Path

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, RelationalReader
from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas.fields import Field, Specification, TableSpec
from PyPoE.table_export.plan import DatExportError, ExportPlan, TableRequest, iter_dat_files


@pytest.fixture
def spec() -> Specification:
    return Specification(1, {"TestSpec.dat": TableSpec(fields=(Field("int", name="Value"),))})


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    data_dir = tmp_path / "Data"
    _ = data_dir.mkdir()
    _ = (data_dir / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER)
    return tmp_path


def test_export_plan_keeps_explicit_path_over_logical_name(spec: Specification) -> None:
    logical_name = "TestSpec.dat"
    exact_path = "Data/TestSpec.datc64"
    names = [logical_name, exact_path, exact_path, logical_name]
    plan = ExportPlan.select(spec, names, Language("English"))
    assert plan.tables == (TableRequest(logical_name, exact_path),)
    assert plan.require_all_tables
    assert not ExportPlan.select(spec, None, Language("English")).require_all_tables


def test_read_dat_files_keeps_zero_row_table(data_root: Path, spec: Specification) -> None:
    plan = ExportPlan.select(spec, ["TestSpec.dat"], Language("English"))
    (table,) = iter_dat_files(plan, data_root)
    assert table.request.key == "TestSpec.dat"
    reader = table.reader
    assert reader.table_data == []
    assert reader.file_length == 12
    assert reader.data_offset == 4


def test_missing_table_raises_with_candidates(data_root: Path, spec: Specification) -> None:
    plan = ExportPlan(
        spec, (TableRequest("Missing.dat", "Missing.dat"),), Language("English"), True
    )
    with pytest.raises(DatExportError) as exc:
        _ = list(iter_dat_files(plan, data_root))

    message = str(exc.value)
    assert "Data/Missing.datc64" in message
    assert str(data_root) in message


@pytest.mark.parametrize(("suffix", "x64"), [(".dat", False), (".dat64", True), (".datc64", True)])
def test_relational_reader_resolves_format_and_falls_back_to_unlocalized(
    tmp_path: Path, suffix: str, x64: bool
) -> None:
    spec = Specification(2, {"TestSpec.dat": TableSpec(fields=(Field("int", name="Value"),))})
    folder = tmp_path / "Data" / "Balance"
    _ = folder.mkdir(parents=True)
    _ = (folder / ("TestSpec" + suffix)).write_bytes(
        struct.pack("<Ii", 1, 42) + DAT_FILE_MAGIC_NUMBER
    )
    reader = RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, language=Language("French")
    )
    assert reader["TestSpec.dat"][0]["Value"] == 42
    assert reader["TestSpec.dat"].x64 is x64


def test_corrupt_localized_table_is_not_silently_replaced(
    tmp_path: Path, spec: Specification
) -> None:
    localized = tmp_path / "Data" / "French"
    _ = localized.mkdir(parents=True)
    _ = (localized / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + b"bad header")
    _ = (localized.parent / "TestSpec.datc64").write_bytes(
        struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER
    )
    reader = RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, language=Language("French")
    )
    with pytest.raises(ValueError, match="magic number"):
        reader["TestSpec.dat64"]


def test_preview_only_decodes_the_visible_prefix(
    data_root: Path, spec: Specification, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from PyPoE.game.formats.dat import Table
    from PyPoE.game.storage.filesystem import FileSystem
    from PyPoE.tui import gem_reader

    size = 10_000
    raw = struct.pack(f"<{size + 1}I", size, *range(size)) + DAT_FILE_MAGIC_NUMBER
    _ = (data_root / "Data/TestSpec.datc64").write_bytes(raw)
    from PyPoE.export.context import DataContext
    from PyPoE.game.formats.identity import Language

    source = DataContext(str(data_root), Language("English"))
    source.__dict__["specification"] = spec
    source.__dict__["file_system"] = FileSystem(root_path=str(data_root))
    visited: list[int] = []
    original = Table.raw_cell

    def read(table: Table, row: int, column: int) -> object:
        _ = visited.append(row)
        return original(table, row, column)

    _ = monkeypatch.setattr(Table, "raw_cell", read)
    _ = monkeypatch.setattr(gem_reader, "LIMIT", 512)
    output = gem_reader._table_preview(source, "TestSpec", 1)
    [preview] = json.loads(output)
    assert len(output.encode()) <= 512
    assert preview["preview_total"] == size
    assert 0 < len(visited) < 100
    assert visited == list(range(len(visited)))
    assert preview["data"] == [[i] for i in range(len(preview["data"]))]
    plan = ExportPlan.select(spec, ["TestSpec"], Language("English"))
    (full,) = iter_dat_files(plan, data_root)
    assert len(full.reader.table_data) == size
    assert full.reader[-1]["Value"] == size - 1
