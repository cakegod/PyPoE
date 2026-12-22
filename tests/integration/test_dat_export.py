"""Run the reader and one export path against the small real table fixture."""

import json
import struct
import sys
from contextlib import nullcontext
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, assert_type
lazy from collections.abc import Callable

import msgspec
import pytest

from pypoe.game import constants
from pypoe.game.formats import dat
from pypoe.game.schemas import load
from pypoe.game.storage.filesystem import FileSystem
from pypoe.support.paths import DEFAULT_CACHE_POE1
from pypoe.wiki.contract import table_export, table_find
from tests.conftest import CliResult, write_bytes, write_text

if TYPE_CHECKING:
    from ._typing import ExporterCli, PoeTables, ProcessResult

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "minimal_data"
TABLE = "ItemClasses.dat"
_EXPECTED_ROWS = 105
_EXPECTED_RECORD_LENGTH = 153
_EXPECTED_QUEST_FLAG = 17
_USAGE_ERROR = 2
_EXPECTED_SCALE = -2.5
FILE_PATH = "Data/ItemClasses.datc64"


class _TableJson(TypedDict):
    filename: str
    data: list[object]
    record_length: NotRequired[int]


class _ObjectTableJson(TypedDict):
    filename: str
    data: list[dict[str, object]]
    record_length: NotRequired[int]


def _tables(text: str) -> list[_TableJson]:
    return msgspec.json.decode(text, type=list[_TableJson])


def _object_tables(text: str) -> list[_ObjectTableJson]:
    return msgspec.json.decode(text, type=list[_ObjectTableJson])


@pytest.mark.ported("dat.goose")
def test_item_classes_fixture_decodes_and_indexes_every_row() -> None:
    data = FileSystem(str(ROOT)).get_file(FILE_PATH)
    specification = load(version=constants.VERSION.GENERATED)
    data_file = dat.DatFile(TABLE, specification)
    reader = assert_type(
        data_file.read(file_path_or_raw=data, use_dat_value=False, x64=True), dat.Table
    )

    assert reader.table_rows == len(reader.table_data) == _EXPECTED_ROWS
    assert reader.cast_size == reader.table_record_length == _EXPECTED_RECORD_LENGTH
    assert (reader[0]["Id"], reader[0]["Name"]) == ("LifeFlask", "Life Flasks")
    assert reader[25]["IdentifyAchievements"] == [9539]
    assert (reader[-1]["Id"], reader[-1]["Name"]) == ("VisualBowArrow", "")

    reader.build_index("Id")
    lookup = reader.index["Id"]
    ids: set[str] = set()
    for row in reader:
        value = row["Id"]
        assert isinstance(value, str)
        ids.add(value)
    assert set(lookup) == ids
    for row in reader:
        value = row["Id"]
        assert isinstance(value, str)
        assert lookup[value].only() is row, value


@pytest.mark.ported("validation.goose")
def test_json_export_path(tmp_path: Path, exporter_cli: ExporterCli) -> None:
    result = exporter_cli("config", "set", "ggpk_path", ROOT)
    assert result.returncode == 0, result.stderr

    target = tmp_path / "itemclasses.json"
    result = exporter_cli("table", "export", TABLE, "--game", "1", "-o", target)
    assert result.returncode == 0, result.stdout + result.stderr

    output = msgspec.json.decode(target.read_bytes(), type=list[_TableJson])
    assert len(output) == 1
    assert output[0]["filename"] == TABLE
    assert len(output[0]["data"]) == _EXPECTED_ROWS


@pytest.fixture
def poe1_cache(tmp_path: Path) -> Path:
    root = tmp_path / DEFAULT_CACHE_POE1 / "3.30.0.6"
    (root / "Data").mkdir(parents=True)
    write_bytes(root / FILE_PATH, (ROOT / FILE_PATH).read_bytes())
    return root


@pytest.mark.parametrize(
    ("folder", "option"),
    [("French", " frEnCh "), ("Japanese", "japanese"), ("french", "french"), ("Custom", "Custom")],
)
@pytest.mark.ported("local_client.goose")
def test_language_override_prefers_the_requested_loose_table(
    poe2_tables: PoeTables, exporter_cli: ExporterCli, folder: str, option: str
) -> None:
    root, table = poe2_tables
    data = root / "Data" / "Balance"
    (data / folder).mkdir()
    table("ClientStrings", "QQ36x", ("Test", "base"))
    table(f"{folder}/ClientStrings", "QQ36x", ("Test", "localized"))
    args = ("table", "export", "ClientStrings", "--data-dir", root, "--objects")

    result = exporter_cli(*args, "--language", option)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[0]["data"][0]["Text"] == "localized"
    # A one-command override must not change the saved language.
    assert _object_tables(exporter_cli(*args).stdout)[0]["data"][0]["Text"] == "base"


@pytest.mark.parametrize("language", ["Frnech", ""])
@pytest.mark.ported("validation.goose")
def test_invalid_language_cannot_replace_a_table_with_english(
    poe1_cache: Path, exporter_cli: ExporterCli, tmp_path: Path, language: str
) -> None:
    target = tmp_path / "items.json"
    write_bytes(target, b"previous export")
    args = ("table", "export", TABLE, "--game", "1", "--data-dir", poe1_cache)
    result = exporter_cli(*args, "--language", language, "--quiet", "-o", target)
    assert result.returncode == 1
    assert not result.stdout
    assert "Invalid language" in result.stderr
    assert target.read_bytes() == b"previous export"


@pytest.mark.parametrize("output_format", ["json", "parquet"])
@pytest.mark.ported("local_client.goose")
def test_two_exact_paths_for_one_table_cannot_replace_the_previous_export(
    poe1_cache: Path, exporter_cli: ExporterCli, tmp_path: Path, output_format: str
) -> None:
    french = "Data/French/ItemClasses.datc64"
    (poe1_cache / french).parent.mkdir()
    write_bytes(poe1_cache / french, bytes(4) + dat.DAT_FILE_MAGIC_NUMBER)

    target = previous = tmp_path / "items.json"
    if output_format == "parquet":
        pytest.importorskip("pyarrow.parquet")
        target = tmp_path / "tables"
        target.mkdir()
        previous = target / "ItemClasses.parquet"
    write_bytes(previous, b"previous export")

    args = (
        "--game",
        "1",
        "--patch",
        poe1_cache.name,
        "--format",
        output_format,
        "--output-dir" if output_format == "parquet" else "-o",
        target,
    )
    for first, last in ((FILE_PATH, french), (french, FILE_PATH)):
        result = exporter_cli("table", "export", first, TABLE, last, *args)
        assert result.returncode == 1
        assert not result.stdout
        assert all(text in result.stderr for text in (first, last, "separately"))
        assert previous.read_bytes() == b"previous export"


@pytest.mark.ported("local_client.goose")
def test_poe1_patch_accepts_loose_files_and_a_matching_manifest(
    poe1_cache: Path, exporter_cli: ExporterCli
) -> None:
    args = ("table", "export", TABLE, "--game", "1", "--patch", poe1_cache.name)
    loose = exporter_cli(*args)
    assert loose.returncode == 0, loose.stderr
    assert len(_tables(loose.stdout)[0]["data"]) == _EXPECTED_ROWS

    write_text(
        poe1_cache / "manifest.json",
        json.dumps({"patch": poe1_cache.name, "tables": {}, "files": {}}),
    )
    pinned = exporter_cli(*args)
    assert pinned.returncode == 0, pinned.stderr
    assert pinned.stdout == loose.stdout


@pytest.mark.parametrize(
    "command", [("table", TABLE), ("item", "Crude Bow")], ids=["table", "item"]
)
@pytest.mark.ported("local_client.goose")
def test_poe1_patch_rejects_a_mislabeled_cache_before_export(
    poe1_cache: Path, exporter_cli: ExporterCli, tmp_path: Path, command: tuple[str, ...]
) -> None:
    write_text(
        poe1_cache / "manifest.json", json.dumps({"patch": "3.30.0.5", "tables": {}, "files": {}})
    )
    target = tmp_path / "existing"
    write_bytes(target, b"previous export")
    result = exporter_cli(
        command[0], "export", *command[1:], "--game", "1", "--patch", poe1_cache.name, "-o", target
    )
    assert result.returncode == 1
    assert not result.stdout
    assert f"Requested build {poe1_cache.name}, cache contains 3.30.0.5" in result.stderr
    assert target.read_bytes() == b"previous export"


@pytest.mark.parametrize(
    "invalid", ["{", '{"tables": {}, "files": {}}'], ids=["malformed", "missing-patch"]
)
@pytest.mark.ported("local_client.goose")
def test_poe1_patch_does_not_treat_a_broken_manifest_as_absent(
    poe1_cache: Path, exporter_cli: ExporterCli, invalid: str
) -> None:
    write_text(poe1_cache / "manifest.json", invalid)
    result = exporter_cli("table", "export", TABLE, "--game", "1", "--patch", poe1_cache.name)
    assert result.returncode == 1
    assert not result.stdout
    assert "Invalid patch manifest" in result.stderr


@pytest.mark.ported("validation.goose")
def test_compact_json_keeps_values(exporter_cli: ExporterCli) -> None:
    args = ("table", "export", TABLE, "--game", "1", "--data-dir", ROOT)
    normal = exporter_cli(*args, "--objects")
    compact = exporter_cli(*args, "--objects", "--compact")
    assert compact.returncode == normal.returncode == 0
    assert compact.stdout.count("\n") == 1
    assert json.loads(compact.stdout) == json.loads(normal.stdout)


@pytest.mark.parametrize(
    "flag", ["--objects", "--compact", "--virtual-fields", "--record-length", "--ascii"]
)
@pytest.mark.ported("validation.goose")
def test_json_only_options_reject_parquet_before_writing(
    flag: str, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    args = ("table", "export", TABLE, "--game", "1", "--data-dir", ROOT)
    folder = tmp_path / "tables"
    result = exporter_cli(*args, "--format", "parquet", flag, "--output-dir", folder)
    assert result.returncode == _USAGE_ERROR
    assert not result.stdout
    assert "JSON output options cannot be used with Parquet" in result.stderr
    assert not folder.exists()


@pytest.mark.parametrize("extra", [(), ("BaseItemTypes",)], ids=["direct", "spooled"])
def test_json_pipe_does_not_flush_partial_chunks(
    poe1_cache: Path,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    extra: tuple[str, ...],
) -> None:
    expected = {TABLE: 105}
    if extra:
        write_bytes(poe1_cache / "Data/BaseItemTypes.datc64", bytes(4) + dat.DAT_FILE_MAGIC_NUMBER)
        expected["BaseItemTypes.dat"] = 0
    pipe = StringIO()
    flushed: list[int] = []
    monkeypatch.setattr(pipe, "flush", lambda: flushed.append(pipe.tell()))
    monkeypatch.setattr(sys, "stdout", pipe)
    result = exporter_cli(
        "table", "export", TABLE, *extra, "--game", "1", "--patch", poe1_cache.name
    )
    assert result.returncode == 0, result.stderr
    output = pipe.getvalue()
    assert sys.stdout is pipe
    assert {t["filename"]: len(t["data"]) for t in _tables(output)} == expected
    assert not [position for position in flushed if 0 < position < len(output)]


@pytest.mark.parametrize(
    ("extra", "errors"), [((), "replace"), (("Stats",), "strict")], ids=["direct", "spooled"]
)
@pytest.mark.ported("local_client.goose")
def test_json_pipe_preserves_unicode_across_legacy_encodings(
    poe2_tables: PoeTables,
    ascii_pipe_cli: Callable[..., tuple[CliResult, bytes]],
    extra: tuple[str, ...],
    errors: str,
) -> None:
    root, table = poe2_tables
    text = "Maelström 雪 🌊"
    table("ClientStrings", "QQ36x", ("Sample", text))
    table("Stats", "")
    args = ("table", "export", "ClientStrings", *extra, "--objects", "--data-dir", root)
    result, output = ascii_pipe_cli(*args, errors=errors)
    assert result.returncode == 0, result.stderr
    assert json.loads(output)[0]["data"][0]["Text"] == text


@pytest.mark.ported("replay.goose")
def test_json_export_poe2_resolves_name_and_explicit_path(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = tmp_path / "poe2"
    client_path = "Data/Balance/ItemClasses.datc64"
    (root / client_path).parent.mkdir(parents=True)
    write_bytes(root / client_path, struct.pack("<I", 0) + dat.DAT_FILE_MAGIC_NUMBER)
    result = exporter_cli("config", "set", "poe2_data_dir", root)
    assert result.returncode == 0, result.stdout + result.stderr

    outputs: list[list[_TableJson]] = []
    for i, request in enumerate((TABLE, client_path)):
        target = tmp_path / f"items-{i}.json"
        result = exporter_cli("table", "export", request, "--record-length", "-o", target)
        assert result.returncode == 0, result.stdout + result.stderr
        outputs.append(_tables(target.read_text(encoding="utf-8")))
    assert outputs[0] == outputs[1]
    assert outputs[0][0]["data"] == []
    assert outputs[0][0].get("record_length") == 0

    target = tmp_path / "missing.json"
    result = exporter_cli("table", "export", "Data/ItemClasses.datc64", "-o", target)
    assert result.returncode == 1
    assert "Data/ItemClasses.datc64" in result.stderr
    assert not target.exists()
    result = exporter_cli("table", "export", "NotATable.dat", "-o", target)
    assert result.returncode == 1
    assert "not in the specification" in result.stderr
    assert not target.exists()


@pytest.mark.parametrize(
    ("build", "folder_name", "has_second_passive"),
    [("1.0.0.2.5", "1.0.0.2.6", False), ("1.0.0.2.6", "1.0.0.2.5", True)],
)
@pytest.mark.ported("replay.goose")
def test_reward_export_follows_manifest_not_folder_name(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    build: str,
    folder_name: str,
    *,
    has_second_passive: bool,
) -> None:
    root = tmp_path / folder_name
    folder = root / "Data" / "Balance"
    folder.mkdir(parents=True)
    write_text(
        root / "manifest.json",
        json.dumps({"patch": build, "files": {}, "tables": {}}),
        encoding="utf-8",
    )

    # Encode independently of the schema. Foreign IDs occupy two words; the second
    # passive was added in 1.0.0.2.6. An older reader can silently ignore this tail.
    def foreign(value: int) -> bytes:
        return struct.pack("<Q8x", value)

    empty_text = struct.pack("<Q", 8)
    row = foreign(0) + foreign(17) + empty_text + foreign(0xFEFEFEFEFEFEFEFE)
    row += empty_text + bytes(1) + empty_text
    if has_second_passive:
        row += foreign(2**32 + 11)
    name = "PassiveSkillQuestStaticRewards"
    write_bytes(
        folder / f"{name}.datc64", struct.pack("<I", 1) + row + dat.DAT_FILE_MAGIC_NUMBER + bytes(4)
    )

    args = ("table", "export", name, "--data-dir", root, "--objects", "--record-length")
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    [table] = _object_tables(result.stdout)
    assert table.get("record_length") == len(row)
    [reward] = table["data"]
    assert reward["PassiveSkill1"] == 0
    assert reward["QuestFlag1"] == _EXPECTED_QUEST_FLAG
    assert reward["QuestFlag2"] is None
    if has_second_passive:
        assert reward["PassiveSkill2"] == 2**32 + 11
    else:
        assert "PassiveSkill2" not in reward

    conflict = exporter_cli(*args, "--patch", folder_name)
    assert conflict.returncode == 1
    assert f"Requested build {folder_name}, cache contains {build}" in conflict.stderr
    assert not conflict.stdout


def _float_table(table: str, last: float) -> bytes:
    # Independent 1.0.0.2.8 layouts. A literal "NaN" string is valid JSON;
    # only the second row's numeric cell can invalidate the export.
    header = struct.pack("<I", 2)
    if table == "SurgeEffects":
        # The only float column here is a list. Both rows share the same Id.
        text = "NaN".encode("utf-16-le") + bytes(4)
        start = len(dat.DAT_FILE_MAGIC_NUMBER) + len(text)
        row = struct.Struct("<QQ8xQQ32x")
        rows = row.pack(8, 0, 1, start) + row.pack(8, 0, 1, start + 4)
        return header + rows + dat.DAT_FILE_MAGIC_NUMBER + text + struct.pack("<ff", 1.25, last)
    row = struct.Struct("<Q8xif")
    return header + row.pack(0, 1, 1.25) + row.pack(0, 2, last) + dat.DAT_FILE_MAGIC_NUMBER


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(("AttackSkillDamageScalingValues", "Scaling", float("nan"))),
        pytest.param(("SurgeEffects", "Data0", float("inf"))),
        pytest.param(("AttackSkillDamageScalingValues", "Scaling", -float("inf"))),
    ],
)
@pytest.mark.ported("local_client.goose")
def test_nonfinite_json_names_the_cell_before_writing(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str, float],
) -> None:
    from pypoe.table_export import json as writer

    table, column, bad = case

    monkeypatch.setattr(writer, "BATCH_ROWS", 1)
    path = tmp_path / "Data/Balance" / f"{table}.datc64"
    path.parent.mkdir(parents=True)
    args = ("table", "export", table, "--data-dir", tmp_path, "--patch", "1.0.0.2.8")
    write_bytes(path, _float_table(table, -2.5))
    valid = exporter_cli(*args, "--objects")
    assert valid.returncode == 0, valid.stderr
    last = _object_tables(valid.stdout)[0]["data"][1]
    if table == "SurgeEffects":
        assert last["Id"] == "NaN"
        assert last[column] == [-2.5]
    else:
        assert last[column] == pytest.approx(_EXPECTED_SCALE)

    write_bytes(path, _float_table(table, bad))
    target = tmp_path / "previous.json"
    write_bytes(target, b"previous export")
    candidate = tmp_path / "candidate.json"
    for options in ((), ("--objects", "--compact", "-o", candidate)):
        result = exporter_cli(*args, *options)
        assert result.returncode == 1
        assert not result.stdout
        assert f"{table}.dat: row 1, column {column}" in result.stderr
        assert "JSON" in result.stderr
        assert "non-finite" in result.stderr
        assert target.read_bytes() == b"previous export"
        assert not candidate.exists()
        assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize("output", ["stdout", "json", "parquet"])
@pytest.mark.ported("local_client.goose")
def test_truncated_last_list_never_publishes_a_partial_batch(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    output: str,
    native_cli: Path | None,
) -> None:
    from pypoe.table_export import json as writer
    from pypoe.table_export import parquet

    if output == "parquet":
        pytest.importorskip("pyarrow")
    monkeypatch.setattr(writer, "BATCH_ROWS", 1)
    monkeypatch.setattr(parquet, "_BATCH_ROWS", 1)
    data = tmp_path / "Data/Balance/SurgeEffects.datc64"
    data.parent.mkdir(parents=True)
    write_bytes(data, _float_table("SurgeEffects", 2.5)[:-1])
    target = tmp_path / "out"
    args = ("table", "export", "SurgeEffects", "--data-dir", tmp_path, "--patch", "1.0.0.2.8")
    flag = "--output-dir" if output == "parquet" else "-o"
    options = () if output == "stdout" else ("--format", output, flag, target)
    with pytest.warns(UserWarning, match="Failed to cast") if native_cli is None else nullcontext():
        result = exporter_cli(*args, *options)
    assert result.returncode == 1
    assert "Cannot decode" in result.stderr
    assert "SurgeEffects" in result.stderr
    assert not result.stdout
    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))
    assert not list(tmp_path.glob(".pypoe-*"))


@pytest.mark.ported("validation.goose")
def test_missing_later_table_leaves_no_partial_json(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    folder = tmp_path / "Data" / "Balance"
    folder.mkdir(parents=True)
    write_bytes(folder / "ItemClasses.datc64", bytes(4) + dat.DAT_FILE_MAGIC_NUMBER)
    args = ("table", "export", "ItemClasses", "Stats", "--data-dir", tmp_path)
    target = tmp_path / "existing.json"
    write_bytes(target, b"previous export")
    candidate = tmp_path / "candidate.json"
    for extra in ((), ("-o", candidate)):
        result = exporter_cli(*args, *extra)
        assert result.returncode == 1
        assert "Stats" in result.stderr
        assert not result.stdout
        assert target.read_bytes() == b"previous export"
        assert not candidate.exists()
        assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize("old_version", ["STABLE", "BETA", "ALPHA", "POE2", "1"])
@pytest.mark.ported("validation.goose")
def test_old_settings_cannot_override_the_current_game(
    exporter_cli: ExporterCli, tmp_path: Path, old_version: str
) -> None:
    config = tmp_path / "old.conf"
    original = f"[Config]\nversion = {old_version}\n"
    write_text(config, original, encoding="utf-8")
    result = exporter_cli(
        "--config", config, "table", "export", TABLE, "--game", "1", "--data-dir", ROOT
    )
    assert result.returncode == 0, result.stderr
    assert _tables(result.stdout)[0]["data"]
    assert config.read_text(encoding="utf-8") == original


@pytest.mark.ported("validation.goose")
def test_explicit_table_invocation_is_profile_free_and_byte_stable(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*args: object) -> None:
        del args
        pytest.fail("An explicit table source and language must not require a default profile")

    monkeypatch.setattr("pypoe.support.settings.config.load", unexpected)
    found = exporter_cli(*table_find("ItemClasses", game=1).argv)
    assert found.returncode == 0
    assert TABLE in found.stdout.splitlines()

    def run(output: Path | None = None) -> ProcessResult:
        request = table_export(
            TABLE, game=1, data_dir=ROOT, language="English", compact=True, output=output
        )
        return exporter_cli(*request.argv)

    printed = run()
    assert printed.returncode == 0
    assert len(_tables(printed.stdout)[0]["data"]) == _EXPECTED_ROWS
    target = tmp_path / "fresh table.json"
    saved = run(target)
    assert saved.returncode == 0
    assert not saved.stdout
    assert target.read_text(encoding="utf-8") == printed.stdout


@pytest.mark.parametrize(
    "relative",
    [
        "Data/French/ItemClasses.dat",
        "Data/French/ItemClasses.dat64",
        "Data/French/ItemClasses.datc64",
        "Data/French/ItemClasses.dat/nested.json",
        "Data/French",
        "manifest.json",
        "Content.ggpk",
        "Bundles2/_.index.bin",
    ],
)
@pytest.mark.ported("validation.goose")
def test_new_output_cannot_shadow_fallback_input_or_metadata(
    poe1_cache: Path, exporter_cli: ExporterCli, tmp_path: Path, relative: str
) -> None:
    alias = tmp_path / "alias"
    alias.symlink_to(poe1_cache, target_is_directory=True)
    target = alias / "Data" / ".." / relative
    args = table_export("ItemClasses", game=1, data_dir=poe1_cache, language="French").argv
    before = exporter_cli(*args)
    assert before.returncode == 0
    assert len(_tables(before.stdout)[0]["data"]) == _EXPECTED_ROWS

    rejected = exporter_cli(*args, "-o", target)
    assert rejected.returncode == 1
    assert not rejected.stdout
    assert "shadow game data" in rejected.stderr
    assert not target.exists()
    assert not (poe1_cache / "Data/French").exists()
    assert exporter_cli(*args).stdout == before.stdout


@pytest.mark.ported("replay.goose")
def test_adjacent_json_is_still_allowed_and_table_selection_is_unchanged(
    poe1_cache: Path, exporter_cli: ExporterCli
) -> None:
    args = table_export("ItemClasses", game=1, data_dir=poe1_cache, language="French").argv
    target = poe1_cache / "Data/French/ItemClasses.json"
    saved = exporter_cli(*args, "-o", target)
    assert saved.returncode == 0
    assert not saved.stdout
    assert target.read_text(encoding="utf-8") == exporter_cli(*args).stdout


@pytest.mark.shared_cli
def test_parquet_directory_cannot_take_a_localized_table_path(
    poe1_cache: Path, exporter_cli: ExporterCli
) -> None:
    pytest.importorskip("pyarrow.parquet")
    target = poe1_cache / "Data/French/ItemClasses.dat"
    rejected = exporter_cli(
        "table",
        "export",
        TABLE,
        "--game",
        "1",
        "--data-dir",
        poe1_cache,
        "--language",
        "French",
        "--format",
        "parquet",
        "--output-dir",
        target,
    )
    assert rejected.returncode == 1
    assert not rejected.stdout
    assert "shadow game data" in rejected.stderr
    assert not target.parent.exists()


@pytest.mark.parametrize("source", [FILE_PATH, "manifest.json"])
@pytest.mark.parametrize("alias", ["same", "symlink", "hardlink"])
@pytest.mark.ported("validation.goose")
def test_table_export_refuses_source_aliases_before_staging(
    poe1_cache: Path,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    alias: str,
) -> None:
    input_path = poe1_cache / source
    if source == "manifest.json":
        write_text(input_path, '{"patch":"3.30.0.6","files":{},"tables":{}}', encoding="utf-8")
    original = input_path.read_bytes()
    target = poe1_cache / "export.json"
    if alias == "same":
        target = input_path
    elif alias == "symlink":
        target.symlink_to(input_path)
    else:
        target.hardlink_to(input_path)

    def unexpected(*args: object, **kwargs: object) -> None:
        del args, kwargs
        pytest.fail("Source collision reached the file writer")

    monkeypatch.setattr("pypoe.cli.commands.tables.atomic_output", unexpected)
    result = exporter_cli(
        *table_export(TABLE, game=1, data_dir=poe1_cache, language="English", output=target).argv
    )
    assert result.returncode == 1
    assert not result.stdout
    assert "already exists" in result.stderr
    assert target.samefile(input_path)
    assert input_path.read_bytes() == original
