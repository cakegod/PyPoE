"""Tests for the DAT export file resolution."""

import struct
from types import SimpleNamespace

import pytest

from PyPoE.cli.exporter.dat.handler import DatExportError, DatExportHandler
from PyPoE.poe.file.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.poe.file.file_system import FileSystem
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


def test_zero_row_table_is_found(data_root, spec):
    handler = DatExportHandler()
    file_system = FileSystem(data_root)

    file_path, raw = handler._find_dat_file(file_system, "Data/", "TestSpec.dat")
    assert file_path == "Data/TestSpec.datc64"
    assert raw[:4] == struct.pack("<I", 0)


def test_read_dat_files_keeps_zero_row_table(data_root, spec, monkeypatch):
    monkeypatch.setattr("PyPoE.cli.exporter.dat.handler.get_content_path", lambda: data_root)
    handler = DatExportHandler()
    args = make_args(["TestSpec.dat"], spec)

    dat_files = handler._read_dat_files(args)

    assert list(dat_files) == ["TestSpec.dat"]
    assert dat_files["TestSpec.dat"].reader.table_data == []
    assert args.files == ["TestSpec.dat"]


def test_missing_table_raises_with_candidates(data_root, spec, monkeypatch):
    monkeypatch.setattr("PyPoE.cli.exporter.dat.handler.get_content_path", lambda: data_root)
    handler = DatExportHandler()
    args = make_args(["Missing.dat"], spec)

    with pytest.raises(DatExportError) as exc:
        handler._read_dat_files(args)

    message = str(exc.value)
    assert "Data/Missing.datc64" in message
    assert data_root in message
