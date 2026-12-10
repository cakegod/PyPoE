"""Run the reader and one export path against the small real table fixture."""

import json
from pathlib import Path

from PyPoE.poe import constants
from PyPoE.poe.file import dat
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load

ROOT = Path(__file__).parent / "fixtures" / "minimal_data"
TABLE = "ItemClasses.dat"
FILE_PATH = "Data/ItemClasses.datc64"


def test_reader_and_specification():
    data = FileSystem(str(ROOT)).get_file(FILE_PATH)
    specification = load(version=constants.VERSION.GENERATED)
    data_file = dat.DatFile(TABLE, specification)
    data_file.read(file_path_or_raw=data, use_dat_value=False, x64=True)

    assert len(data_file.reader.table_data) == 105


def test_json_export_path(tmp_path, exporter_cli):
    for key, value in (("version", "GENERATED"), ("ggpk_path", ROOT)):
        result = exporter_cli("config", "set", key, value)
        assert result.returncode == 0, result.stdout + result.stderr

    target = tmp_path / "itemclasses.json"
    result = exporter_cli("dat", "json", target, "--files", TABLE)
    assert result.returncode == 0, result.stdout + result.stderr

    with open(target, encoding="utf-8") as handle:
        output = json.load(handle)

    assert len(output) == 1
    assert output[0]["filename"] == TABLE
    assert len(output[0]["data"]) == 105
