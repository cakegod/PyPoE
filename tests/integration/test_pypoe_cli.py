"""Exercise the unified command with no user config or game installation."""

import json
import os
import shlex
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from PyPoE import __version__
from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2
from PyPoE.game.storage.bundle import Index

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def pypoe(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home), PYTHONPATH=str(REPO))
    env.pop("PYPOE2_DATA_DIR", None)

    def run(*args, **overrides):
        return subprocess.run(
            [sys.executable, "-m", "PyPoE", *map(str, args)],
            env=env | overrides,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=45,
        )

    return run


def test_help_and_version_do_not_need_config(pypoe, tmp_path):
    assert pypoe("--version").stdout.strip() == f"PyPoE {__version__}"
    assert not list((tmp_path / "home").iterdir())
    corrupt = tmp_path / "bad.conf"
    corrupt.write_text("[Config\nbroken", encoding="utf-8")
    result = pypoe("--config", corrupt, "export", "table", "--help")
    assert result.returncode == 0, result.stderr
    assert "Parquet directory" in result.stdout
    result = pypoe("--config", corrupt, "settings")
    assert result.returncode == 1
    assert "Could not read config" in result.stderr
    assert "--config PATH" in result.stderr
    assert corrupt.read_text() == "[Config\nbroken"


def test_read_only_config_set_get_and_unset(pypoe, tmp_path):
    path = tmp_path / "profiles" / "local.conf"
    result = pypoe("--config", path, "settings")
    assert result.returncode == 0, result.stderr
    assert "English [default]" in result.stdout
    assert not path.parent.exists()
    result = pypoe("--config", path, "settings", "set", "language", "French")
    assert result.returncode == 0, result.stderr
    before = path.read_bytes()
    result = pypoe("--config", path, "settings", "get", "language")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "French\n"
    assert path.read_bytes() == before
    result = pypoe("--config", path, "settings", "unset", "language")
    assert result.returncode == 0, result.stderr
    assert pypoe("--config", path, "settings", "get", "language").stdout == "English\n"
    assert not list((tmp_path / "home").iterdir())


def test_dat_discovery_and_explicit_source_overrides(pypoe, tmp_path):
    cfg = tmp_path / "stale.conf"
    cfg.write_text("[Config]\npoe2_data_dir = /path/that/is/not/present\n", encoding="utf-8")
    root = tmp_path / "game data"
    file = root / "Data" / "Balance" / "ItemClasses.datc64"
    file.parent.mkdir(parents=True)
    file.write_bytes(bytes(4) + DAT_FILE_MAGIC_NUMBER)
    result = pypoe("--config", cfg, "data", "tables", "itemclasses.dat")
    assert result.returncode == 0, result.stderr
    assert "ItemClasses.dat" in result.stdout.splitlines()
    target = tmp_path / "new" / "outputs" / "items.json"
    result = pypoe(
        "--config",
        cfg,
        "export",
        "table",
        "itemclasses",
        "--data-dir",
        root,
        "-o",
        target,
        PYPOE2_DATA_DIR="/invalid/environment/override",
    )
    assert result.returncode == 0, result.stderr
    assert str(root) in result.stderr
    before = target.read_bytes()
    assert json.loads(before)[0]["filename"] == "ItemClasses.dat"
    result = pypoe("export", "table", "ItemClasess", "-o", target, "--data-dir", root)
    assert result.returncode == 1 and "Did you mean ItemClasses.dat" in result.stderr
    assert target.read_bytes() == before
    result = pypoe("export", "table")
    assert result.returncode == 1 and "Give one or more table names" in result.stderr


def test_fetch_check_is_config_free_and_offline(pypoe, tmp_path):
    config = tmp_path / "broken.conf"
    config.write_text("invalid config file", encoding="utf-8")
    cache = tmp_path / "custom cache"
    result = pypoe("--config", config, "data", "download", "0.5.5.10", "--cache", cache, "--check")
    assert result.returncode == 1
    assert "cache incomplete" in result.stderr and "without --check" in result.stderr
    assert shlex.split(result.stderr.splitlines()[-1]) == [
        "pypoe",
        "data",
        "download",
        "0.5.5.10",
        "--cache",
        str(cache),
    ]
    assert not cache.exists()


def test_wiki_pin_does_not_fall_back_to_saved_data(pypoe, tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    index = tmp_path / ".cache/pypoe2/99.0.0" / Index.PATH
    index.parent.mkdir(parents=True)
    index.touch()
    result = pypoe("export", "all", "--patch", "99.0.1", PYPOE2_DATA_DIR=str(root))
    assert result.returncode == 1
    assert "pypoe data download 99.0.1" in result.stderr


@pytest.mark.parametrize(
    "command",
    ["advanced", "wiki", "poe2wiki", "dat", "fetch", "unique", "gem-review", "config", "setup"],
)
def test_old_commands_are_not_routes(pypoe, command):
    result = pypoe(command, "--help")
    assert result.returncode == 2 and "invalid choice" in result.stderr


@pytest.mark.parametrize("flag", ["--wiki", "--wiki-password", "--wiki-purge-cache", "--publish"])
def test_export_rejects_wiki_write_flags(pypoe, flag):
    result = pypoe("export", "ascendancy", "Deadeye", flag)
    assert result.returncode == 2 and f"unrecognized arguments: {flag}" in result.stderr


def test_quick_unique_is_offline_and_has_clean_output(pypoe, tmp_path):
    result = pypoe("export", "unique", "Widowhail")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("{{Item\n")
    assert "Widowhail" in result.stdout
    target = tmp_path / "export" / "widowhail.wiki"
    saved = pypoe("export", "unique", "Widowhail", "-o", target)
    assert saved.returncode == 0, saved.stderr
    assert not saved.stdout
    assert str(target) in saved.stderr
    quiet = pypoe("export", "unique", "Widowhail", "-o", target, "--quiet")
    assert quiet.returncode == 0 and not quiet.stdout and not quiet.stderr
    assert target.read_text() == result.stdout
    missing = pypoe("export", "unique", "No Such Unique", "-o", target, "--quiet")
    assert missing.returncode == 1 and "No matching export" in missing.stderr
    assert target.read_text() == result.stdout


def test_quick_table_prints_json_without_progress(pypoe, tmp_path):
    root = tmp_path / "game"
    table = root / "Data" / "Balance" / "ItemClasses.datc64"
    table.parent.mkdir(parents=True)
    table.write_bytes(bytes(4) + DAT_FILE_MAGIC_NUMBER)
    result = pypoe("export", "table", "ItemClasses", "--data-dir", root)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[0]["filename"] == "ItemClasses.dat"
    assert "Reading DAT tables" in result.stderr


def test_home_help_has_only_task_oriented_commands(pypoe):
    result = pypoe()
    assert result.returncode == 0, result.stderr
    for command in ("gem", "update", "export", "data", "settings"):
        assert command in result.stdout
    assert "poe2wiki" not in result.stdout and "gem-review" not in result.stdout


def test_general_flags_work_after_the_task(pypoe, tmp_path):
    path = tmp_path / "options.conf"
    assert pypoe("settings", "set", "language", "French", "--config", path).returncode == 0
    result = pypoe("settings", "get", "language", "--config", path)
    assert result.stdout == "French\n"


def test_update_requires_explicit_publication(pypoe):
    result = pypoe("update")
    assert result.returncode == 0 and "preview" in result.stdout and "publish" in result.stdout
    assert pypoe("update", "preview").returncode == 2
    assert pypoe("update", "publish").returncode == 2
    assert pypoe("update", "publish", "plan.json", "--patch", "1.0.0.1").returncode == 2


def test_lua_export_keeps_records_in_separate_modules(pypoe, tmp_path):
    args = ("export", "unique", "Widowhail", "Andvarius", "--format", "lua")
    result = pypoe(*args)
    assert result.returncode == 1, result.stderr
    assert "--split -o DIR" in result.stderr
    assert not result.stdout

    out = tmp_path / "modules"
    result = pypoe(*args, "--split", "-o", out)
    assert result.returncode == 0, result.stderr
    assert {file.name for file in out.iterdir()} == {"unique_Widowhail.lua", "unique_Andvarius.lua"}
    assert (out / "unique_Widowhail.lua").read_text().startswith('return {\n    ["rarity_id"]')


def test_poe2_gem_skill_selector_points_to_the_canonical_export(pypoe):
    result = pypoe("export", "skill", "--gem", "Falling Thunder")
    assert result.returncode == 1, result.stderr
    assert "use 'pypoe gem export NAME'" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    ("old", "task"), [("gem", "export"), ("gem-audit", "check"), ("source", "inspect")]
)
def test_retired_gem_routes_explain_the_replacement(pypoe, old, task):
    result = pypoe("export", old)
    assert result.returncode == 2
    assert f"Use: pypoe gem {task}" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    ("words", "hint"),
    [
        (("settings", "get", "langauge"), "language"),
        (("export", "lua", "tagz"), "tags"),
        (("data", "tabels"), "pypoe data tables"),
        (("update", "preveiw"), "pypoe update preview"),
        (("gem", "chekc"), "pypoe gem check"),
        (("gem", "check", "--ptach"), "--patch"),
    ],
)
def test_typo_suggestions_are_local_to_the_task(pypoe, words, hint):
    result = pypoe(*words)
    assert result.returncode == 2
    assert f"Did you mean '{hint}'?" in result.stderr
    assert not result.stdout


def test_gem_help_needs_no_client_or_config(pypoe, tmp_path):
    result = pypoe("gem")
    assert result.returncode == 0
    assert DEFAULT_BUILD.value in result.stdout
    assert all(f"pypoe gem {task}" in result.stdout for task in ("export", "inspect", "check"))
    assert not list((tmp_path / "home").iterdir())


def test_find_and_export_snapshot_names_without_config(pypoe, tmp_path):
    bad_config = tmp_path / "bad.conf"
    bad_config.write_text("[Config", encoding="utf-8")
    result = pypoe("data", "uniques", "WiDoWh", "--config", bad_config)
    assert result.returncode == 0 and not result.stderr
    assert "Widowhail" in result.stdout.splitlines()

    target = tmp_path / "old.wiki"
    target.write_text("unchanged", encoding="utf-8")
    typo = pypoe("export", "unique", "Andvarius", "widwhail", "-o", target, "--quiet")
    assert typo.returncode == 1 and not typo.stdout
    assert "Did you mean Widowhail?" in typo.stderr
    assert "pypoe data uniques" in typo.stderr
    assert target.read_text() == "unchanged"


def test_bundled_agnar_is_discoverable_and_exportable_offline(pypoe):
    search = pypoe("data", "uniques", "agnar")
    assert search.returncode == 0
    assert search.stdout.splitlines().count("Agnar") == 1
    draft = pypoe("export", "unique", "Agnar")
    assert draft.returncode == 0, draft.stderr
    text = " ".join(draft.stdout.split())
    assert "|name = Agnar" in text
    assert "|base_item = Vampiric Longsword" in text
    assert "|class_id = Two Hand Sword" in text
    assert "Fangs of Agnar" in text
    assert "|explicit6_text =" in text


def test_custom_snapshot_uses_the_same_names_for_search_and_export(pypoe, tmp_path):
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(
        json.dumps(
            {"uniques": [{"name": "Custom Bow", "base_item": "Crude Bow", "class_id": "Bow"}]}
        ),
        encoding="utf-8",
    )
    options = ["--snapshot", snapshot]
    result = pypoe("data", "uniques", *options)
    assert result.stdout == "Custom Bow\n"
    export = pypoe("export", "unique", result.stdout.strip(), *options)
    assert export.returncode == 0 and "Custom Bow" in export.stdout
    unquoted = pypoe("export", "unique", "custom", "BOW", *options)
    assert unquoted.stdout == export.stdout
    assert pypoe("data", "uniques", "Custom", "b", *options).stdout == result.stdout
    snapshot.write_text("[]", encoding="utf-8")
    invalid = pypoe("data", "uniques", *options)
    assert invalid.returncode == 1 and not invalid.stdout
    assert "no uniques list" in invalid.stderr


def test_table_search_suggests_a_real_name(pypoe):
    result = pypoe("data", "tables", "itemclases")
    assert result.returncode == 1 and not result.stdout
    assert "Did you mean ItemClasses.dat?" in result.stderr
    assert "DatExportError" not in result.stderr
    export = pypoe("export", "table", "ItemClases", "--data-dir", "missing")
    assert export.returncode == 1 and "Did you mean ItemClasses.dat?" in export.stderr


def test_output_paths_checked_before_loading_or_fetching_data(pypoe, tmp_path):
    existing = tmp_path / "existing"
    existing.write_text("unchanged", encoding="utf-8")
    for args, target, reason in (
        (["export", "table", "ItemClasses"], tmp_path, "output file"),
        (["export", "unique", "--all", "--split"], existing, "directory"),
        (["gem", "export", "Ice Nova"], existing, "already exists"),
        (["update", "preview", "Short Bow"], existing, "already exists"),
        (["update", "site"], "-", "directory"),
        (["export", "all"], "-", "directory"),
    ):
        result = pypoe(*args, "-o", target)
        assert result.returncode in (1, 2) and not result.stdout
        assert reason in result.stderr
        assert "Traceback" not in result.stderr
    assert existing.read_text() == "unchanged"
    assert not (tmp_path / "-").exists()


def test_schema_stdout_and_nested_file_match_and_protect_source(pypoe, tmp_path):
    source = tmp_path / "schema.json"
    original = '{"tables":[]}'
    source.write_text(original, encoding="utf-8")
    args = ["data", "schema", source, "-o"]
    piped = pypoe(*args, "-")
    assert piped.returncode == 0 and "Specification(" in piped.stdout
    assert not (tmp_path / "-").exists()
    output = tmp_path / "nested" / "schema.py"
    assert pypoe(*args, output).returncode == 0
    assert output.read_text(encoding="utf-8") == piped.stdout
    assert pypoe(*args, source).returncode == 1
    assert source.read_text() == original


def test_table_discovery_and_export_use_the_same_build(pypoe, tmp_path):
    root = tmp_path / DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value
    table = root / "Data/Balance/IndexableMonsterMods.datc64"
    table.parent.mkdir(parents=True)
    table.write_bytes(struct.pack("<6i", 1, 5, 8, 2, 12, 15) + DAT_FILE_MAGIC_NUMBER)
    name = "IndexableMonsterMods"
    found = pypoe("data", "tables", name)
    assert found.returncode == 0 and found.stdout.strip() == f"{name}.dat"
    for extra in ((), ("--patch", DEFAULT_BUILD.value), ("--data-dir", root)):
        result = pypoe("export", "table", name, "--objects", *extra)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)[0]["data"] == [
            {"Index": 5, "ModsRow": 8, "Unknown0": 2, "Unknown1": 12, "Unknown2": 15}
        ]

    old = "0.5.5.10"
    assert pypoe("data", "tables", name, "--patch", old).returncode == 1
    args = ("export", "table", name, "--data-dir", root)
    result = pypoe(*args, "--patch", old)
    assert result.returncode == 1 and "not in the specification" in result.stderr


def test_table_export_checks_a_renamed_cache_manifest_before_writing(pypoe, tmp_path):
    root = tmp_path / "local-client"
    table = root / "Data/Balance/GrantedEffects.datc64"
    table.parent.mkdir(parents=True)
    table.write_bytes(bytes(4) + DAT_FILE_MAGIC_NUMBER)
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"patch": "0.5.5.10", "files": {}, "tables": {}}))

    args = ("export", "table", "GrantedEffects", "--data-dir", root, "--objects")
    result = pypoe(*args)
    assert result.returncode == 0, result.stderr
    assert "Unknown7" not in json.loads(result.stdout)[0]["header"]
    target = tmp_path / "keep.json"
    target.write_text("previous export")
    conflict = pypoe(*args, "--patch", "1.0.0.1", "-o", target)
    assert conflict.returncode == 1 and "cache contains 0.5.5.10" in conflict.stderr
    assert target.read_text() == "previous export"
    manifest.write_text("[]")
    invalid = pypoe(*args)
    assert invalid.returncode == 1 and "Invalid patch manifest" in invalid.stderr


def test_offline_check_suggests_repairs_for_the_selected_build_and_tables(pypoe, tmp_path):
    options = [
        "--cache",
        str(tmp_path / "custom root"),
        "--table",
        "Stats",
        "--table",
        "ItemClasses",
    ]
    for build, extra in [(DEFAULT_BUILD.value, []), ("3.2.1", ["3.2.1", "--game", "1"])]:
        check = pypoe("data", "download", *extra, *options, "--check")
        assert check.returncode == 1 and not check.stdout
        assert shlex.split(check.stderr.splitlines()[-1]) == [
            "pypoe",
            "data",
            "download",
            build,
            *extra[1:],
            *options,
        ]
