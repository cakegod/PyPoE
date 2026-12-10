"""Run the reader and one export path against the small real table fixture."""

import json
from pathlib import Path
from types import SimpleNamespace

from PyPoE.cli.exporter import config
from PyPoE.cli.exporter.core import setup_config
from PyPoE.cli.exporter.dat.parsers.json import JSONExportHandler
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


def test_json_export_path(tmp_path):
    if "version" not in config.optionspec:
        setup_config()
    old_ggpk_path = config.get_option("ggpk_path")
    config.set_option("version", constants.VERSION.GENERATED)
    config.set_option("ggpk_path", str(ROOT))
    config.set_option("language", "English")

    target = tmp_path / "itemclasses.json"
    args = SimpleNamespace(
        files=[TABLE],
        language="English",
        target=str(target),
        use_object_format=False,
        include_virtual_fields=False,
        ascii=False,
        include_record_length=False,
    )
    try:
        JSONExportHandler.__new__(JSONExportHandler).handle(args)
    finally:
        config.set_option("ggpk_path", old_ggpk_path)

    with open(target, encoding="utf-8") as handle:
        output = json.load(handle)

    assert len(output) == 1
    assert output[0]["filename"] == TABLE
    assert len(output[0]["data"]) == 105
