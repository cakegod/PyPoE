"""Run the reader and one export path against the small real table fixture."""

import json
import struct
from pathlib import Path
from typing import assert_type

from PyPoE.game import constants
from PyPoE.game.formats import dat
from PyPoE.game.schemas import load
from PyPoE.game.storage.filesystem import FileSystem

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "minimal_data"
TABLE = "ItemClasses.dat"
FILE_PATH = "Data/ItemClasses.datc64"


def test_reader_and_specification():
    data = FileSystem(str(ROOT)).get_file(FILE_PATH)
    specification = load(version=constants.VERSION.GENERATED)
    data_file = dat.DatFile(TABLE, specification)
    reader = assert_type(
        data_file.read(file_path_or_raw=data, use_dat_value=False, x64=True), dat.Table
    )

    assert len(reader.table_data) == 105


def test_json_export_path(tmp_path, exporter_cli):
    result = exporter_cli("settings", "set", "ggpk_path", ROOT)
    assert result.returncode == 0, result.stderr

    target = tmp_path / "itemclasses.json"
    result = exporter_cli("export", "table", TABLE, "--game", "1", "-o", target)
    assert result.returncode == 0, result.stdout + result.stderr

    with open(target, encoding="utf-8") as handle:
        output = json.load(handle)

    assert len(output) == 1
    assert output[0]["filename"] == TABLE
    assert len(output[0]["data"]) == 105


def test_compact_json_keeps_values_and_rejects_parquet(tmp_path, exporter_cli):
    args = ("export", "table", TABLE, "--game", "1", "--data-dir", ROOT)
    normal = exporter_cli(*args, "--objects")
    compact = exporter_cli(*args, "--objects", "--compact")
    assert compact.returncode == normal.returncode == 0
    assert compact.stdout.count("\n") == 1
    assert json.loads(compact.stdout) == json.loads(normal.stdout)

    folder = tmp_path / "tables"
    result = exporter_cli(*args, "--format", "parquet", "--compact", "-o", folder)
    assert result.returncode == 1
    assert "JSON output options" in result.stderr
    assert not folder.exists()


def test_json_export_poe2_resolves_name_and_explicit_path(tmp_path, exporter_cli):
    root = tmp_path / "poe2"
    client_path = "Data/Balance/ItemClasses.datc64"
    (root / client_path).parent.mkdir(parents=True)
    (root / client_path).write_bytes(struct.pack("<I", 0) + dat.DAT_FILE_MAGIC_NUMBER)
    for key, value in (("version", "POE2"), ("poe2_data_dir", root)):
        result = exporter_cli("settings", "set", key, value)
        assert result.returncode == 0, result.stdout + result.stderr

    outputs = []
    for i, request in enumerate((TABLE, client_path)):
        target = tmp_path / f"items-{i}.json"
        result = exporter_cli("export", "table", request, "--record-length", "-o", target)
        assert result.returncode == 0, result.stdout + result.stderr
        outputs.append(json.loads(target.read_text()))
    assert outputs[0] == outputs[1]
    assert outputs[0][0]["data"] == []
    assert outputs[0][0]["record_length"] == 0

    target = tmp_path / "missing.json"
    result = exporter_cli("export", "table", "Data/ItemClasses.datc64", "-o", target)
    assert result.returncode == 1
    assert "Data/ItemClasses.datc64" in result.stderr
    assert not target.exists()
    result = exporter_cli("export", "table", "NotATable.dat", "-o", target)
    assert result.returncode == 1
    assert "not in the specification" in result.stderr
    assert not target.exists()


def test_missing_later_table_leaves_no_partial_json(tmp_path, exporter_cli):
    folder = tmp_path / "Data" / "Balance"
    folder.mkdir(parents=True)
    (folder / "ItemClasses.datc64").write_bytes(bytes(4) + dat.DAT_FILE_MAGIC_NUMBER)
    args = ("export", "table", "ItemClasses", "Stats", "--data-dir", tmp_path)
    target = tmp_path / "existing.json"
    target.write_bytes(b"previous export")
    for extra in ((), ("-o", target)):
        result = exporter_cli(*args, *extra)
        assert result.returncode == 1
        assert "Stats" in result.stderr
        assert not result.stdout
        assert target.read_bytes() == b"previous export"
        assert not list(tmp_path.glob("*.part"))


def test_poe1_uses_generated_schema_by_default_but_respects_explicit_choices(exporter_cli):
    args = ("export", "table", TABLE, "--game", "1", "--data-dir", ROOT)
    assert exporter_cli(*args).returncode == 0
    assert exporter_cli("settings", "set", "version", "STABLE").returncode == 0
    legacy = exporter_cli(*args)
    assert legacy.returncode == 1 and "STABLE" in legacy.stderr
    assert exporter_cli(*args, "--schema", "generated").returncode == 0
    assert exporter_cli("settings", "set", "version", "POE2").returncode == 0
    assert exporter_cli(*args).returncode == 0
