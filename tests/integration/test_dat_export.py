"""Run the reader and one export path against the small real table fixture."""

import json
import struct
from pathlib import Path
from typing import assert_type

import pytest

from PyPoE.game import constants
from PyPoE.game.formats import dat
from PyPoE.game.schemas import load
from PyPoE.game.storage.filesystem import FileSystem

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "minimal_data"
TABLE = "ItemClasses.dat"
FILE_PATH = "Data/ItemClasses.datc64"


def test_item_classes_fixture_decodes_and_indexes_every_row():
    data = FileSystem(str(ROOT)).get_file(FILE_PATH)
    specification = load(version=constants.VERSION.GENERATED)
    data_file = dat.DatFile(TABLE, specification)
    reader = assert_type(
        data_file.read(file_path_or_raw=data, use_dat_value=False, x64=True), dat.Table
    )

    assert reader.table_rows == len(reader.table_data) == 105
    assert reader.cast_size == reader.table_record_length == 153
    assert (reader[0]["Id"], reader[0]["Name"]) == ("LifeFlask", "Life Flasks")
    assert reader[25]["IdentifyAchievements"] == [9539]
    assert (reader[-1]["Id"], reader[-1]["Name"]) == ("VisualBowArrow", "")

    reader.build_index("Id")
    lookup = reader.index["Id"]
    assert set(lookup) == {row["Id"] for row in reader}
    for row in reader:
        assert lookup[row["Id"]].only() is row, row["Id"]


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
    result = exporter_cli("settings", "set", "poe2_data_dir", root)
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


@pytest.mark.parametrize(
    ("build", "folder_name", "has_second_passive"),
    [("1.0.0.2.5", "1.0.0.2.6", False), ("1.0.0.2.6", "1.0.0.2.5", True)],
)
def test_reward_export_follows_manifest_not_folder_name(
    tmp_path, exporter_cli, build, folder_name, has_second_passive
):
    root = tmp_path / folder_name
    folder = root / "Data" / "Balance"
    folder.mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"patch": build, "files": {}, "tables": {}}), encoding="utf-8"
    )

    # Encode independently of the schema. Foreign IDs occupy two words; the second
    # passive was added in 1.0.0.2.6. An older reader can silently ignore this tail.
    def foreign(value):
        return struct.pack("<Q8x", value)

    empty_text = struct.pack("<Q", 8)
    row = foreign(0) + foreign(17) + empty_text + foreign(0xFEFEFEFEFEFEFEFE)
    row += empty_text + bytes(1) + empty_text
    if has_second_passive:
        row += foreign(2**32 + 11)
    name = "PassiveSkillQuestStaticRewards"
    (folder / f"{name}.datc64").write_bytes(
        struct.pack("<I", 1) + row + dat.DAT_FILE_MAGIC_NUMBER + bytes(4)
    )

    args = ("export", "table", name, "--data-dir", root, "--objects", "--record-length")
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    [table] = json.loads(result.stdout)
    assert table["record_length"] == len(row)
    [reward] = table["data"]
    assert reward["PassiveSkill1"] == 0
    assert reward["QuestFlag1"] == 17
    assert reward["QuestFlag2"] is None
    if has_second_passive:
        assert reward["PassiveSkill2"] == 2**32 + 11
    else:
        assert "PassiveSkill2" not in reward

    conflict = exporter_cli(*args, "--patch", folder_name)
    assert conflict.returncode == 1
    assert f"Requested build {folder_name}, cache contains {build}" in conflict.stderr
    assert not conflict.stdout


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


@pytest.mark.parametrize("old_version", ["STABLE", "BETA", "ALPHA", "POE2", "1"])
def test_old_settings_cannot_override_the_current_game(exporter_cli, tmp_path, old_version):
    config = tmp_path / "old.conf"
    original = f"[Config]\nversion = {old_version}\n"
    config.write_text(original, encoding="utf-8")
    result = exporter_cli(
        "--config", config, "export", "table", TABLE, "--game", "1", "--data-dir", ROOT
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[0]["data"]
    assert config.read_text(encoding="utf-8") == original
