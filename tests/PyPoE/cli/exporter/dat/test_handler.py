"""Tests for the DAT export file resolution."""

import struct
from types import SimpleNamespace

import pytest

from PyPoE.cli.exporter.dat.handler import DatExportError, DatExportHandler
from PyPoE.poe.file.dat import DAT_FILE_MAGIC_NUMBER, RelationalReader
from PyPoE.poe.file.specification.fields import Field, File, Specification


@pytest.fixture
def spec():
    return Specification(1, {"TestSpec.dat": File(fields=(Field("int", name="Value"),))})


@pytest.fixture
def data_root(tmp_path):
    data_dir = tmp_path / "Data"
    data_dir.mkdir()
    (data_dir / "TestSpec.datc64").write_bytes(struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER)
    return str(tmp_path)


def make_args(files, spec):
    return SimpleNamespace(files=files, language="English", spec=spec, fail_on_missing=True)


def test_read_dat_files_keeps_zero_row_table(data_root, spec, monkeypatch):
    monkeypatch.setattr("PyPoE.cli.exporter.dat.handler.get_content_path", lambda sequel: data_root)
    handler = DatExportHandler()
    args = make_args(["TestSpec.dat"], spec)

    dat_files = handler._read_dat_files(args)

    assert list(dat_files) == ["TestSpec.dat"]
    reader = dat_files["TestSpec.dat"].reader
    assert reader.table_data == []
    assert reader.file_length == 12
    assert reader.data_offset == 4
    assert args.files == ["TestSpec.dat"]


def test_missing_table_raises_with_candidates(data_root, spec, monkeypatch):
    monkeypatch.setattr("PyPoE.cli.exporter.dat.handler.get_content_path", lambda sequel: data_root)
    handler = DatExportHandler()
    args = make_args(["Missing.dat"], spec)

    with pytest.raises(DatExportError) as exc:
        handler._read_dat_files(args)

    message = str(exc.value)
    assert "Data/Missing.datc64" in message
    assert data_root in message


@pytest.mark.parametrize("suffix, x64", [(".dat", False), (".dat64", True), (".datc64", True)])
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
