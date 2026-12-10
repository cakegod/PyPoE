"""Tests for the DAT export file resolution."""

import struct

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, RelationalReader
from PyPoE.game.schemas.fields import Field, File, Specification
from PyPoE.table_export.command import DatExportError, DatExportHandler, ExportPlan, TableRequest


@pytest.fixture
def spec():
    return Specification(1, {"TestSpec.dat": File(fields=(Field("int", name="Value"),))})


@pytest.fixture
def data_root(tmp_path):
    data_dir = tmp_path / "Data"
    data_dir.mkdir()
    (data_dir / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER)
    return str(tmp_path)


def test_export_plan_keeps_explicit_path_over_logical_name(spec):
    logical_name = "TestSpec.dat"
    exact_path = "Data/TestSpec.datc64"
    plan = ExportPlan.select(spec, [logical_name, exact_path, logical_name], "English")
    assert plan.tables == (TableRequest(logical_name, exact_path),)
    assert plan.require_all_tables
    assert not ExportPlan.select(spec, None, "English").require_all_tables


def test_read_dat_files_keeps_zero_row_table(data_root, spec, monkeypatch):
    monkeypatch.setattr("PyPoE.table_export.command.get_content_path", lambda sequel: data_root)
    handler = DatExportHandler()
    plan = ExportPlan.select(spec, ["TestSpec.dat"], "English")
    (table,) = handler._iter_dat_files(plan)
    assert table.request.key == "TestSpec.dat"
    reader = table.reader
    assert reader.table_data == []
    assert reader.file_length == 12
    assert reader.data_offset == 4


def test_missing_table_raises_with_candidates(data_root, spec, monkeypatch):
    monkeypatch.setattr("PyPoE.table_export.command.get_content_path", lambda sequel: data_root)
    handler = DatExportHandler()
    plan = ExportPlan(spec, (TableRequest("Missing.dat", "Missing.dat"),), "English", True)
    with pytest.raises(DatExportError) as exc:
        list(handler._iter_dat_files(plan))

    message = str(exc.value)
    assert "Data/Missing.datc64" in message
    assert data_root in message


@pytest.mark.parametrize(("suffix", "x64"), [(".dat", False), (".dat64", True), (".datc64", True)])
def test_relational_reader_resolves_format_and_falls_back_to_unlocalized(tmp_path, suffix, x64):
    spec = Specification(2, {"TestSpec.dat": File(fields=(Field("int", name="Value"),))})
    folder = tmp_path / "Data" / "Balance"
    folder.mkdir(parents=True)
    (folder / ("TestSpec" + suffix)).write_bytes(struct.pack("<Ii", 1, 42) + DAT_FILE_MAGIC_NUMBER)
    reader = RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, language="French"
    )
    assert reader["TestSpec.dat"][0]["Value"] == 42
    assert reader["TestSpec.dat"].x64 is x64


def test_corrupt_localized_table_is_not_silently_replaced(tmp_path, spec):
    localized = tmp_path / "Data" / "French"
    localized.mkdir(parents=True)
    (localized / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + b"bad header")
    (localized.parent / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER)
    reader = RelationalReader(
        path_or_file_system=str(tmp_path), specification=spec, language="French"
    )
    with pytest.raises(ValueError, match="magic number"):
        reader["TestSpec.dat64"]
