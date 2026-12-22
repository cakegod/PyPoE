"""Exercise public CLI contracts; spawn a process only for interpreter boundaries."""

import json
import os
import shlex
import struct
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast
lazy from collections.abc import Callable

import pytest

from pypoe import __version__
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.support.paths import DEFAULT_CACHE_POE2
from tests._process import DEVNULL, ProcessResult, run_process
from tests.conftest import write_bytes, write_text

from ._typing import ExporterCli, PoeTables, attr, decode_objects

if TYPE_CHECKING:
    from pypoe.export.options import BuilderOptions

_USAGE_ERROR = 2
REPO = Path(__file__).resolve().parents[2]


_EXPECTED_ITEM_PAGES = 2


@pytest.fixture
def module_cli(tmp_path: Path, native_cli: Path | None) -> Callable[..., ProcessResult]:
    home = tmp_path / "home"
    home.mkdir()
    env = dict(
        os.environ,
        HOME=str(home),
        APPDATA=str(home),
        USERPROFILE=str(home),
        PYTHONPATH=str(REPO),
        PYTHONIOENCODING="utf-8",
        COLUMNS="100",
    )
    env = {
        key: value
        for key, value in env.items()
        if key not in {"PYPOE2_DATA_DIR", "PYPOE_BOT_USER", "PYPOE_BOT_PASSWORD"}
    }

    command = [str(native_cli)] if native_cli else [sys.executable, "-m", "pypoe"]

    def run(*args: object) -> ProcessResult:
        return run_process(
            [*command, *map(str, args)],
            env=env,
            cwd=tmp_path,
            capture_output=True,
            encoding="utf-8",
            stdin=DEVNULL,
            timeout=15,
            check=False,
        )

    return run


@pytest.mark.ported("validation.goose")
def test_module_version_is_read_only(
    module_cli: Callable[..., ProcessResult], tmp_path: Path
) -> None:
    result = module_cli("--version")
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"PyPoE {__version__}\n"
    assert not result.stderr
    assert not list((tmp_path / "home").iterdir())


@pytest.mark.parametrize(
    ("arguments", "code", "reason"),
    [
        pytest.param(
            ("config", "show", "--config", "."), 1, "Could not read config", id="runtime-error"
        ),
        pytest.param(
            ("config", "get", "langauge"), 2, "Did you mean 'language'?", id="parse-error"
        ),
    ],
)
@pytest.mark.ported("validation.goose")
def test_module_propagates_error_status_and_stderr(
    module_cli: Callable[..., ProcessResult],
    arguments: tuple[str, ...],
    code: int,
    reason: str,
) -> None:
    result = module_cli(*arguments)
    assert result.returncode == code
    assert not result.stdout
    assert reason in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    ("words", "hint"),
    [
        (("gem", "check", "--fail-on-change"), "requires --baseline"),
        (("item", "export", "Crude Bow", "--game", "1", "--language", "French"), "PoE 2 only"),
        (("gem", "inspect", "Spark", "--base-revision", "123"), "requires --article"),
        (
            ("gem", "inspect", "Spark", "--base-revision", "0", "--article", "missing"),
            "must be positive",
        ),
        (
            (
                "item",
                "export",
                "Crude Bow",
                "--game",
                "1",
                "--patch",
                "3.30.0.9",
                "--data-dir",
                ".",
            ),
            "use --patch or --data-dir",
        ),
    ],
)
@pytest.mark.ported("workflows.goose")
def test_conflicting_options_are_usage_errors_even_with_an_unreadable_profile(
    exporter_cli: ExporterCli, words: tuple[str, ...], hint: str
) -> None:
    rejected = exporter_cli("--config", ".", *words)
    assert rejected.returncode == _USAGE_ERROR
    assert not rejected.stdout
    assert hint in rejected.stderr
    assert "Could not read config" not in rejected.stderr


@pytest.mark.parametrize(
    "route",
    [
        ("item", "find"),
        ("gem", "find"),
        ("gem", "inspect", "Spark"),
        ("item", "export", "Crude Bow"),
        ("gem", "export", "Spark"),
    ],
)
@pytest.mark.ported("workflows.goose")
def test_local_read_language_does_not_supply_a_source(
    route: tuple[str, ...], exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    result = exporter_cli(*route, "--offline", "--language", "English")
    assert result.returncode == 1
    assert not result.stdout
    assert "No local PoE 2 data found" in result.stderr
    assert not (tmp_path / ".cache").exists()

    for language in ("", "Frnech"):
        invalid = exporter_cli(*route, "--config", ".", "--language", language)
        assert invalid.returncode == _USAGE_ERROR
        assert not invalid.stdout
        assert "--language" in invalid.stderr
        assert "Could not read config" not in invalid.stderr


@pytest.mark.ported("workflows.goose")
@pytest.mark.parametrize("route", ["area", "mastery", "gem"])
def test_wiki_export_help_matches_route_usage(exporter_cli: ExporterCli, route: str) -> None:
    result = exporter_cli(route, "export", "--help")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"Usage: pypoe {route} export")
    assert not result.stderr


@pytest.mark.ported("workflows.goose")
@pytest.mark.parametrize("route", ["area", "mastery", "gem"])
def test_wiki_group_help_matches_navigation(exporter_cli: ExporterCli, route: str) -> None:
    for words in ((route, "--help"), (route,)):
        result = exporter_cli(*words)
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith(f"Usage: pypoe {route} COMMAND ...")
        assert not result.stderr


@pytest.mark.ported("cli.goose")
@pytest.mark.parametrize(
    ("words", "reason"),
    [
        (
            ("area", "export", "--rows", "0", "1", "--data-dir", "a", "--data-dir", "b"),
            "argument --data-dir: can only be supplied once",
        ),
        (
            ("mastery", "export", "--filter-id", "A", "--filter-id", "B", "--rows", "0", "1"),
            "argument --filter-id: can only be supplied once",
        ),
        (
            ("gem", "export", "--id", "bad", "--id", "worse"),
            "argument --id: can only be supplied once",
        ),
        (
            ("gem", "export", "Foo", "-o", "a", "-o", "b"),
            "argument -o/--output: can only be supplied once",
        ),
        (
            ("area", "export", "--filter-id", "", "--rows", "0", "1"),
            "argument --filter-id: give a pattern, or use --all to select every row",
        ),
        (
            ("area", "export", "--patch", "1", "--rows", "0", "1"),
            "argument --patch: Invalid patch version '1'; expected dotted numbers",
        ),
        (
            ("gem", "export", "--language", "Klingon"),
            "argument --language: Invalid language 'Klingon'. Choose from English, French, German, Portuguese, Russian, Spanish, Thai, Simplified Chinese, Traditional Chinese, Korean, Japanese.",
        ),
        (
            ("mastery", "export", "--rows", "0", "1", "--patch", "3.30.0.9.2", "--data-dir", "x"),
            "argument --data-dir: not allowed with argument --patch",
        ),
    ],
)
def test_wiki_export_rejects_repeated_and_invalid_options(
    exporter_cli: ExporterCli, words: tuple[str, ...], reason: str
) -> None:
    result = exporter_cli(*words)
    assert result.returncode == _USAGE_ERROR
    assert reason in result.stderr
    assert not result.stdout


@pytest.mark.ported("replay.goose")
def test_gem_export_rejects_existing_directory_output(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    target = tmp_path / "gemdir"
    target.mkdir()
    result = exporter_cli("gem", "export", "Uncut Skill Gem (Level 5)", "-o", target, "--offline")
    assert result.returncode == 1
    assert result.stderr == f"Error: Expected an output file, found a directory: {target}\n"


@pytest.mark.ported("replay.goose")
def test_item_export_accepts_images_dir(exporter_cli: ExporterCli) -> None:
    result = exporter_cli("item", "export", "--images-dir", "images")
    assert result.returncode == _USAGE_ERROR
    assert "Give a name or choose a selection" in result.stderr
    assert "unrecognized arguments" not in result.stderr


@pytest.mark.ported("validation.goose")
def test_mastery_export_accepts_images_dir(exporter_cli: ExporterCli, tmp_path: Path) -> None:
    result = exporter_cli(
        "mastery",
        "export",
        "--rows",
        "0",
        "1",
        "--images-dir",
        "images",
        "--data-dir",
        tmp_path / "absent",
    )
    assert result.returncode == 1
    assert "unrecognized arguments" not in result.stderr


@pytest.mark.ported("cli.goose")
@pytest.mark.parametrize(
    ("words", "reason"),
    [
        (
            ("area", "export", "--rows", "0", "1", "--id", "X"),
            "argument --id: not allowed with argument --rows",
        ),
        (("area", "export", "Foo", "--all"), "Use names or a selection flag, not both"),
        (
            ("area", "export", "--game", "1", "--language", "French", "--rows", "0", "1"),
            "--language for area export is PoE 2 only. For PoE 1 use --config FILE.",
        ),
        (("mastery", "export", "--game", "1"), "unrecognized arguments: --game"),
        (("mastery", "export", "--language", "French"), "unrecognized arguments: --language"),
        (("mastery", "export"), "Give a name or choose a selection such as --id, --rows or --all"),
        (("gem", "export"), "one of the arguments NAME --id --all is required"),
        (("gem", "export", "--id", "bad"), "--id needs the exact Metadata/... identifier."),
        (
            ("mod", "export", "--rows", "0", "1", "--id", "X"),
            "argument --id: not allowed with argument --rows",
        ),
    ],
)
def test_wiki_export_selectors_reject_conflicts(
    exporter_cli: ExporterCli, words: tuple[str, ...], reason: str
) -> None:
    result = exporter_cli(*words)
    assert result.returncode == _USAGE_ERROR
    assert reason in result.stderr
    assert not result.stdout


@pytest.mark.ported("validation.goose")
def test_help_ignores_corrupt_profile_but_settings_reports_it(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    corrupt = tmp_path / "bad.conf"
    write_text(corrupt, "[Config\nbroken", encoding="utf-8")
    result = exporter_cli("--config", corrupt, "table", "export", "--help")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Usage: pypoe table export")
    assert not result.stderr
    result = exporter_cli("--config", corrupt, "config", "show")
    assert result.returncode == 1
    assert not result.stdout
    assert "Could not read config" in result.stderr
    assert str(corrupt) in result.stderr
    assert "--config PATH" in result.stderr
    assert corrupt.read_text(encoding="utf-8") == "[Config\nbroken"


@pytest.mark.ported("validation.goose")
def test_module_settings_persist_between_processes(
    module_cli: Callable[..., ProcessResult], tmp_path: Path
) -> None:
    path = tmp_path / "profiles" / "local.conf"
    result = module_cli("--config", path, "config", "show")
    assert result.returncode == 0, result.stderr
    assert "English [default]" in result.stdout
    assert not path.parent.exists()
    result = module_cli("--config", path, "config", "set", "language", "French")
    assert result.returncode == 0, result.stderr
    before = path.read_bytes()
    result = module_cli("--config", path, "config", "get", "language")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "French\n"
    assert path.read_bytes() == before
    result = module_cli("--config", path, "config", "unset", "language")
    assert result.returncode == 0, result.stderr
    restored = module_cli("--config", path, "config", "get", "language")
    assert restored.returncode == 0
    assert not restored.stderr
    assert restored.stdout == "English\n"
    assert not list((tmp_path / "home").iterdir())


@pytest.mark.shared_cli
def test_settings_reset_hint_only_changes_the_selected_profile(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert exporter_cli("config", "set", "language", "French").returncode == 0
    profile = tmp_path / "L'équipe #2.conf"
    write_text(profile, "[Config]\nlanguage = Francais\n", encoding="utf-8")
    shown = exporter_cli("--config", profile.name, "config", "show")
    assert shown.returncode == 0
    assert "Reset with " in shown.stdout
    command = shown.stdout.partition("Reset with ")[2].splitlines()[0]
    executable, *args = shlex.split(command)
    assert executable == "pypoe"

    # A relative --config should still target the original file when copied elsewhere.
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    reset = exporter_cli(*args)
    assert reset.returncode == 0, reset.stderr
    assert exporter_cli("config", "get", "language").stdout == "French\n"
    assert exporter_cli("config", "get", "language", "--config", profile).stdout == "English\n"


@pytest.mark.shared_cli
def test_dat_discovery_and_explicit_source_overrides(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "stale.conf"
    write_text(
        cfg, f"[Config]\npoe2_data_dir = {tmp_path / 'absent-profile-data'}\n", encoding="utf-8"
    )
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "absent-environment-data"))
    root = tmp_path / "game data"
    file = root / "Data" / "Balance" / "ItemClasses.datc64"
    file.parent.mkdir(parents=True)
    write_bytes(file, bytes(4) + DAT_FILE_MAGIC_NUMBER)
    result = exporter_cli("--config", cfg, "table", "find", "itemclasses.dat")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines().count("ItemClasses.dat") == 1
    assert not result.stderr
    target = tmp_path / "new" / "outputs" / "items.json"
    result = exporter_cli(
        "--config",
        cfg,
        "table",
        "export",
        "itemclasses",
        "--data-dir",
        root,
        "-o",
        target,
    )
    assert result.returncode == 0, result.stderr
    assert str(root) in result.stderr
    assert not result.stdout
    before = target.read_bytes()
    [table] = decode_objects(before)
    assert table["filename"] == "ItemClasses.dat"
    assert table["data"] == []
    result = exporter_cli("table", "export", "ItemClasess", "-o", target, "--data-dir", root)
    assert result.returncode == 1
    assert not result.stdout
    assert "Did you mean ItemClasses.dat?" in result.stderr
    assert target.read_bytes() == before
    result = exporter_cli("table", "export")
    assert result.returncode == _USAGE_ERROR
    assert not result.stdout
    assert "Give one or more table names" in result.stderr


@pytest.mark.ported("replay.goose")
def test_fetch_check_is_config_free_and_offline(exporter_cli: ExporterCli, tmp_path: Path) -> None:
    config = tmp_path / "broken.conf"
    write_text(config, "invalid config file", encoding="utf-8")
    cache = tmp_path / "custom cache"
    result = exporter_cli(
        "--config", config, "build", "verify", "--patch", "0.5.5.10", "--cache-dir", cache
    )
    assert result.returncode == 1
    assert "cache incomplete" in result.stderr
    assert "Repair this build" in result.stderr
    assert shlex.split(result.stderr.splitlines()[-1]) == [
        "pypoe",
        "build",
        "download",
        "--patch",
        "0.5.5.10",
        "--cache-dir",
        str(cache),
    ]
    assert not cache.exists()


@pytest.mark.parametrize("source", ["profile", "environment", "different-cache"])
@pytest.mark.ported("replay.goose")
def test_wiki_export_requires_the_exact_pinned_build(
    exporter_cli: ExporterCli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
) -> None:
    root = tmp_path / "local-client"
    args = []
    if source == "different-cache":
        root = tmp_path / DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value
    elif source == "environment":
        monkeypatch.setenv("PYPOE2_DATA_DIR", str(root))
    else:
        config = tmp_path / "profile.conf"
        write_text(config, f"[Config]\npoe2_data_dir = {root}\n", encoding="utf-8")
        args = ["--config", config]
    (root / "Data" / "Balance").mkdir(parents=True)

    target = tmp_path / "release"
    result = exporter_cli(*args, "batch", "export", "--patch", "99.0.1", "--output-dir", target)
    assert result.returncode == 1
    assert not result.stdout
    assert "Patch 99.0.1 not found" in result.stderr
    assert "pypoe build download --patch 99.0.1" in result.stderr
    assert not target.exists()


@pytest.mark.parametrize(
    "command",
    [
        "advanced",
        "data",
        "poe2wiki",
        "dat",
        "fetch",
        "export",
        "gem-review",
        "settings",
        "setup",
        "update",
    ],
)
@pytest.mark.ported("cli.goose")
def test_old_commands_are_not_routes(exporter_cli: ExporterCli, command: str) -> None:
    result = exporter_cli(command, "--help")
    assert result.returncode == _USAGE_ERROR
    assert "invalid choice" in result.stderr


@pytest.mark.parametrize("flag", ["--wiki", "--wiki-password", "--wiki-purge-cache", "--publish"])
@pytest.mark.ported("cli.goose")
def test_export_rejects_wiki_write_flags(exporter_cli: ExporterCli, flag: str) -> None:
    result = exporter_cli("ascendancy", "export", "Deadeye", flag)
    assert result.returncode == _USAGE_ERROR
    assert f"unrecognized arguments: {flag}" in result.stderr


@pytest.mark.ported("validation.goose")
def test_quick_unique_is_offline_and_has_clean_output(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    result = exporter_cli("unique", "export", "Widowhail")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("{{Item\n")
    assert "Widowhail" in result.stdout
    target = tmp_path / "export" / "widowhail.wiki"
    saved = exporter_cli("unique", "export", "Widowhail", "-o", target)
    assert saved.returncode == 0, saved.stderr
    assert not saved.stdout
    assert str(target) in saved.stderr
    quiet = exporter_cli("unique", "export", "Widowhail", "-o", tmp_path / "quiet.wiki", "--quiet")
    assert quiet.returncode == 0
    assert not quiet.stdout
    assert not quiet.stderr
    assert target.read_text() == result.stdout
    missing = exporter_cli("unique", "export", "No Such Unique", "-o", target, "--quiet")
    assert missing.returncode == 1
    assert "No matching export" in missing.stderr
    assert target.read_text() == result.stdout


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            (
                ("Invoker", "Deadeye"),
                ("DeadeyeX", "Invoker", "Wrong Name"),
                ("DeadeyeX", "Wrong Name"),
            )
        ),
        pytest.param(
            (
                ("--id", "Monk1", "--id", "Ranger1"),
                ("--id", "Monk1", "--id", "Ranger9"),
                ("Ranger9",),
            )
        ),
    ],
    ids=["names", "ids"],
)
@pytest.mark.ported("replay.goose")
def test_incomplete_selection_cannot_replace_a_complete_draft(
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]],
) -> None:
    complete, incomplete, missing = case
    root, table = poe2_tables
    # Id, Name and FlavourText from two enabled ascendancies.
    table(
        "Ascendancy",
        "Q36xQQ105x",
        ("Ranger1", "Deadeye", "Aim true."),
        ("Monk1", "Invoker", "Focus."),
    )
    target = tmp_path / "classes.wiki"
    options = ("--patch", root.name, "--quiet", "-o", target)
    first = exporter_cli("ascendancy", "export", *complete, *options)
    assert first.returncode == 0, first.stderr
    draft = target.read_bytes()
    assert draft.index(b"Invoker") < draft.index(b"Deadeye")

    repeat = exporter_cli("ascendancy", "export", *incomplete, *options)
    assert repeat.returncode == 1
    assert not repeat.stdout
    assert all(term in repeat.stderr for term in missing)
    assert target.read_bytes() == draft


@pytest.fixture
def fragment_export(poe2_tables: PoeTables) -> tuple[str, ...]:
    root, table = poe2_tables
    # In 1.0, MapFragment and AtlasCurrency share their display name.
    table(
        "ItemClasses",
        "QQ134x",
        ("MapFragment", "Map Fragments"),
        ("AtlasCurrency", "Map Fragments"),
        ("Relic", "Relics"),
    )
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ8x297x",
        ("Metadata/Items/Test/Bloom", 1, 1, 1, "Sacred Bloom", "Base", 1, null),
        ("Metadata/Items/Test/Urn", 2, 1, 2, "Urn Relic", "Base", 1, null),
        ("Metadata/Items/Test/King", 0, 1, 1, "Head of the King", "Base", 1, null),
    )
    table("CurrencyItems", "Q8xi12xQ16xQ161x", (2, 1, "", ""))
    return "item", "export", "--patch", root.name, "--quiet"


@pytest.mark.shared_cli
def test_class_name_matches_every_id_once_in_item_order(
    fragment_export: tuple[str, ...], exporter_cli: ExporterCli
) -> None:
    name = ("--class", "Map Fragments")
    selected = exporter_cli(*fragment_export, *name, *name)
    ids = exporter_cli(*fragment_export, "--class-id", "MapFragment", "--class-id", "AtlasCurrency")
    assert selected.returncode == ids.returncode == 0, (selected.stderr, ids.stderr)
    assert selected.stdout == ids.stdout
    assert selected.stdout.count("{{Item") == _EXPECTED_ITEM_PAGES
    assert "Urn Relic" not in selected.stdout
    assert selected.stdout.index("Sacred Bloom") < selected.stdout.index("Head of the King")

    filtered = exporter_cli(*fragment_export, *name, "--filter-name", "^Sacred Bloom$")
    narrow = exporter_cli(*fragment_export, "--class-id", "AtlasCurrency")
    assert filtered.returncode == narrow.returncode == 0
    assert filtered.stdout == narrow.stdout
    assert filtered.stdout.count("{{Item") == 1


@pytest.mark.parametrize(("flag", "valid"), [("--class", "Relics"), ("--class-id", "Relic")])
@pytest.mark.ported("replay.goose")
def test_unknown_class_cannot_broaden_or_truncate_export(
    fragment_export: tuple[str, ...],
    exporter_cli: ExporterCli,
    tmp_path: Path,
    flag: str,
    valid: str,
) -> None:
    target = tmp_path / "items.wiki"
    write_bytes(target, b"reviewed draft")
    for args in [(), (flag, valid)]:
        result = exporter_cli(*fragment_export, *args, flag, "MissingClass", "-o", target)
        assert result.returncode == 1
        assert not result.stdout
        assert "MissingClass" in result.stderr
        assert "--debug" not in result.stderr
        assert target.read_bytes() == b"reviewed draft"


@pytest.mark.ported("replay.goose")
def test_quick_table_prints_json_without_progress(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root = tmp_path / "game"
    table = root / "Data" / "Balance" / "ItemClasses.datc64"
    table.parent.mkdir(parents=True)
    write_bytes(table, bytes(4) + DAT_FILE_MAGIC_NUMBER)
    result = exporter_cli("table", "export", "ItemClasses", "--data-dir", root)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[0]["filename"] == "ItemClasses.dat"
    assert "Reading DAT tables" in result.stderr


@pytest.mark.ported("workflows.goose")
def test_module_without_args_shows_task_help_when_not_a_tty(
    module_cli: Callable[..., ProcessResult], tmp_path: Path
) -> None:
    result = module_cli()
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    _, heading, rest = result.stdout.partition("\nCommands:\n")
    assert heading, result.stdout
    commands = rest.partition("\nOptions:\n")[0]
    assert {line.split()[0] for line in commands.splitlines() if line.startswith("    ")} == {
        "start",
        "tui",
        "config",
        "unique",
        "item",
        "gem",
        "table",
        "skill",
        "mod",
        "passive",
        "area",
        "monster",
        "ascendancy",
        "mastery",
        "incursion",
        "map",
        "module",
        "batch",
        "build",
        "schema",
        "wiki",
        "site",
    }
    assert not list((tmp_path / "home").iterdir())


@pytest.mark.ported("workflows.goose")
def test_general_flags_work_after_the_task(exporter_cli: ExporterCli, tmp_path: Path) -> None:
    path = tmp_path / "options.conf"
    saved = exporter_cli("config", "set", "language", "French", "--config", path)
    assert saved.returncode == 0, saved.stderr
    assert path.is_file()
    result = exporter_cli("config", "get", "language", "--config", path)
    assert result.returncode == 0
    assert not result.stderr
    assert result.stdout == "French\n"
    assert not list((tmp_path / "home").iterdir())


@pytest.mark.ported("workflows.goose")
def test_update_without_a_subcommand_explains_preview_and_publish(
    exporter_cli: ExporterCli,
) -> None:
    result = exporter_cli("wiki")
    assert result.returncode == 0
    assert not result.stderr
    assert all(action in result.stdout for action in ("compare", "review", "publish", "verify"))


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        pytest.param(("review",), "missing RUN", id="review-requires-run"),
        pytest.param(
            ("publish", "--sha256", "4" * 64), "missing APPROVAL", id="publish-requires-approval"
        ),
        pytest.param(
            ("publish", "approval.json", "--sha256", "f" * 64, "--patch", "1.0.0.1"),
            "unrecognized arguments: --patch",
            id="publish-cannot-override-reviewed-build",
        ),
    ],
)
@pytest.mark.ported("workflows.goose")
def test_update_rejects_incomplete_or_unreviewed_arguments(
    exporter_cli: ExporterCli, arguments: tuple[str, ...], reason: str
) -> None:
    result = exporter_cli("wiki", *arguments)
    assert result.returncode == _USAGE_ERROR
    assert not result.stdout
    assert reason in result.stderr


@pytest.mark.ported("validation.goose")
def test_lua_export_keeps_records_in_separate_modules(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    args = ("unique", "export", "Widowhail", "Andvarius", "--format", "lua")
    result = exporter_cli(*args)
    assert result.returncode == 1, result.stderr
    assert "--output-dir DIR" in result.stderr
    assert not result.stdout

    out = tmp_path / "modules"
    result = exporter_cli(*args, "--output-dir", out)
    assert result.returncode == 0, result.stderr
    assert {file.name for file in out.iterdir()} == {"unique_Widowhail.lua", "unique_Andvarius.lua"}
    assert (out / "unique_Widowhail.lua").read_text().startswith('return {\n    ["rarity_id"]')


@pytest.mark.ported("replay.goose")
def test_lua_export_keeps_the_lookup_separate_from_the_data(
    poe2_tables: PoeTables, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root, table = poe2_tables
    table("MinimapIcons", "Q18xQ8x", ("Gate", "Town Gate"), ("Chest", "Treasure"))
    args = ("module", "export", "minimap", "--data-dir", root)
    prior = tmp_path / "minimap.lua"
    write_bytes(prior, b"-- reviewed module")
    for destination in (("-o", prior), ()):
        result = exporter_cli(*args, *destination)
        assert result.returncode == 1
        assert not result.stdout
        assert "--output-dir DIR" in result.stderr
        assert prior.read_bytes() == b"-- reviewed module"

    out = tmp_path / "modules"
    result = exporter_cli(*args, "--output-dir", out)
    assert result.returncode == 0, result.stderr
    files = {path.name: path.read_text(encoding="utf-8") for path in out.iterdir()}
    assert files.keys() == {"lua_module_minimap_icons.lua", "lua_module_minimap_icons_lookup.lua"}
    rows = files["lua_module_minimap_icons.lua"]
    lookup = files["lua_module_minimap_icons_lookup.lua"]
    assert rows.index("id = 'Gate'") < rows.index("id = 'Chest'")
    assert "Gate = 1," in lookup
    assert "Chest = 2," in lookup
    assert all(text.count("return data") == 1 for text in files.values())


@pytest.mark.ported("replay.goose")
def test_gem_tags_export_quotes_localized_lookup_keys(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    table(
        "GemTags",
        "QQ48x",
        ("Dexterity", "[Dexterity|Dextérité]"),
        ("LowEnergyShield", "Bouclier d'énergie Bas"),
        ("Hidden", ""),
    )
    result = exporter_cli("module", "export", "gemtags", "--data-dir", root)
    assert result.returncode == 0, result.stderr
    tags, lookup = result.stdout.split("data.lookup = ")
    assert "Hidden =" in tags
    assert "['Dextérité'] = 'Dexterity'," in lookup
    assert r"['Bouclier d\'énergie Bas'] = 'LowEnergyShield'," in lookup
    assert "Hidden" not in lookup


@pytest.mark.ported("workflows.goose")
def test_poe2_gem_skill_selector_points_to_the_canonical_export(
    exporter_cli: ExporterCli,
) -> None:
    result = exporter_cli("skill", "export", "--gem", "Falling Thunder")
    assert result.returncode == _USAGE_ERROR, result.stderr
    assert "use 'pypoe gem export NAME'" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    ("old", "task"), [("gem", "export"), ("gem-audit", "check"), ("source", "inspect")]
)
@pytest.mark.ported("workflows.goose")
def test_retired_gem_routes_are_not_aliases(exporter_cli: ExporterCli, old: str, task: str) -> None:
    result = exporter_cli("export", old)
    assert result.returncode == _USAGE_ERROR
    assert "invalid choice" in result.stderr
    assert not result.stdout
    assert exporter_cli("gem", task, "--help").returncode == 0


@pytest.mark.parametrize(
    ("words", "hint"),
    [
        (("config", "get", "langauge"), "language"),
        (("module", "export", "tagz"), "tags"),
        (("table", "fnid"), "pypoe table find"),
        (("wiki", "reveiw"), "pypoe wiki review"),
        (("gem", "chekc"), "pypoe gem check"),
        (("gem", "check", "--ptach"), "--patch"),
    ],
)
@pytest.mark.ported("workflows.goose")
def test_typo_suggestions_are_local_to_the_task(
    exporter_cli: ExporterCli, words: tuple[str, ...], hint: str
) -> None:
    result = exporter_cli(*words)
    assert result.returncode == _USAGE_ERROR
    assert f"Did you mean '{hint}'?" in result.stderr
    assert not result.stdout


@pytest.mark.ported("workflows.goose")
def test_gem_help_needs_no_client_or_config(exporter_cli: ExporterCli, tmp_path: Path) -> None:
    result = exporter_cli("gem")
    assert result.returncode == 0
    assert DEFAULT_BUILD.value in result.stdout
    assert all(f"pypoe gem {task}" in result.stdout for task in ("export", "inspect", "check"))
    assert not list((tmp_path / "home").iterdir())


@pytest.mark.ported("replay.goose")
def test_find_and_export_snapshot_names_without_config(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    bad_config = tmp_path / "bad.conf"
    write_text(bad_config, "[Config", encoding="utf-8")
    result = exporter_cli("unique", "find", "WiDoWh", "--config", bad_config)
    assert result.returncode == 0
    assert not result.stderr
    assert "Widowhail" in result.stdout.splitlines()

    target = tmp_path / "old.wiki"
    write_text(target, "unchanged", encoding="utf-8")
    typo = exporter_cli("unique", "export", "Andvarius", "widwhail", "-o", target, "--quiet")
    assert typo.returncode == 1
    assert not typo.stdout
    assert "Did you mean Widowhail?" in typo.stderr
    assert "pypoe unique find" in typo.stderr
    assert target.read_text() == "unchanged"


@pytest.mark.ported("validation.goose")
def test_bundled_agnar_is_discoverable_and_exportable_offline(
    exporter_cli: ExporterCli,
) -> None:
    search = exporter_cli("unique", "find", "agnar")
    assert search.returncode == 0
    assert search.stdout.splitlines().count("Agnar") == 1
    draft = exporter_cli("unique", "export", "Agnar")
    assert draft.returncode == 0, draft.stderr
    text = " ".join(draft.stdout.split())
    assert "|name = Agnar" in text
    assert "|base_item = Vampiric Longsword" in text
    assert "|class_id = Two Hand Sword" in text
    assert "Fangs of Agnar" in text
    assert "|explicit6_text =" in text


@pytest.mark.ported("validation.goose")
def test_custom_snapshot_uses_the_same_names_for_search_and_export(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    snapshot = tmp_path / "snapshot.json"
    write_text(
        snapshot,
        json.dumps(
            {"uniques": [{"name": "Custom Bow", "base_item": "Crude Bow", "class_id": "Bow"}]}
        ),
        encoding="utf-8",
    )
    options = ["--unique-snapshot", snapshot]
    result = exporter_cli("unique", "find", *options)
    assert result.stdout == "Custom Bow\n"
    export = exporter_cli("unique", "export", result.stdout.strip(), *options)
    assert export.returncode == 0
    assert "Custom Bow" in export.stdout
    unquoted = exporter_cli("unique", "export", "custom", "BOW", *options)
    assert unquoted.returncode == 1
    assert not unquoted.stdout
    assert exporter_cli("unique", "find", "Custom", "b", *options).returncode == _USAGE_ERROR
    assert exporter_cli("unique", "find", "Custom b", *options).stdout == result.stdout
    write_text(snapshot, "[]", encoding="utf-8")
    invalid = exporter_cli("unique", "find", *options)
    assert invalid.returncode == 1
    assert not invalid.stdout
    assert "no uniques list" in invalid.stderr


@pytest.mark.parametrize(("fmt", "suffix"), [("wikitext", "txt"), ("lua", "lua")])
@pytest.mark.parametrize("conflict", ["snapshot", "directory", "none"])
@pytest.mark.ported("workflows.goose")
def test_split_export_checks_all_final_paths_before_replacing_any_drafts(
    exporter_cli: ExporterCli,
    tmp_path: Path,
    fmt: str,
    suffix: str,
    conflict: str,
) -> None:
    destination = tmp_path / "drafts"
    first = destination / f"unique_First.{suffix}"
    if conflict != "none":
        destination.mkdir()
        write_text(first, "manual edits")
    # Apply filename sanitization and the Lua extension before checking the destination.
    last = destination / f"unique_Last_One.{suffix}"
    snapshot = last if conflict == "snapshot" else tmp_path / "input.json"
    if conflict == "directory":
        last.mkdir()
    rows = [
        {"name": name, "class_id": "Bow", "base_item": "Crude Bow"}
        for name in ("First", "Last:One")
    ]
    original = json.dumps({"uniques": rows}).encode()
    write_bytes(snapshot, original)

    result = exporter_cli(
        "unique",
        "export",
        "--all",
        "--unique-snapshot",
        snapshot,
        "--format",
        fmt,
        "--output-dir",
        destination,
    )
    assert snapshot.read_bytes() == original
    assert not result.stdout
    assert not list(tmp_path.glob("*.part"))
    if conflict == "none":
        assert result.returncode == 0, result.stderr
        assert "First" in first.read_text()
        assert "Last:One" in last.read_text()
    else:
        assert result.returncode == 1
        assert first.read_text() == "manual edits"
        assert str(destination) in result.stderr
        assert "already exists" in result.stderr
        if conflict == "directory":
            assert last.is_dir()


@pytest.mark.ported("workflows.goose")
def test_table_search_suggests_a_real_name(exporter_cli: ExporterCli) -> None:
    result = exporter_cli("table", "find", "itemclases")
    assert result.returncode == 0
    assert not result.stdout
    assert not result.stderr
    export = exporter_cli("table", "export", "ItemClases", "--data-dir", "missing")
    assert export.returncode == 1
    assert "Did you mean ItemClasses.dat?" in export.stderr


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            (("table", "export", "ItemClasses", "-o"), ".", 1, "output file"), id="table-needs-file"
        ),
        pytest.param(
            (
                ("unique", "export", "--all", "--unique-snapshot", "missing.json", "--output-dir"),
                "existing",
                2,
                "expected a directory, found a file",
            ),
            id="split-unique-needs-directory",
        ),
        pytest.param(
            (("gem", "package", "Ice Nova", "--output-dir"), "existing", 2, "expected a directory"),
            id="gem-no-overwrite",
        ),
        pytest.param(
            (
                ("wiki", "compare", "--live", "--page", "Short Bow", "--state-dir"),
                "existing",
                2,
                "expected a directory",
            ),
            id="comparison-state-directory",
        ),
        pytest.param(
            (("site", "export", "--output-dir"), "-", 2, "not stdout"), id="site-cannot-stream"
        ),
        pytest.param(
            (("batch", "export", "--output-dir"), "-", 2, "not stdout"), id="batch-cannot-stream"
        ),
    ],
)
@pytest.mark.ported("validation.goose")
def test_output_paths_checked_before_loading_or_fetching_data(
    exporter_cli: ExporterCli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[tuple[str, ...], str, int, str],
) -> None:
    args, target, code, reason = case
    existing = tmp_path / "existing"
    write_text(existing, "unchanged", encoding="utf-8")
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "absent-client"))

    result = exporter_cli(*args, target)
    assert result.returncode == code
    assert not result.stdout
    assert reason in result.stderr
    assert "Traceback" not in result.stderr
    assert existing.read_text(encoding="utf-8") == "unchanged"
    assert not (tmp_path / "-").exists()


@pytest.mark.ported("validation.goose")
def test_schema_stdout_and_nested_file_match_and_protect_source(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    source = tmp_path / "schema.json"
    original = '{"tables":[]}'
    write_text(source, original, encoding="utf-8")
    args = ["schema", "generate", source, "-o"]
    piped = exporter_cli(*args, "-")
    assert piped.returncode == 0, piped.stderr
    assert exporter_cli(*args[:-1]) == piped
    assert "Specification(" in piped.stdout
    assert not (tmp_path / "-").exists()
    output = tmp_path / "nested" / "schema.py"
    written = exporter_cli(*args, output)
    assert written.returncode == 0
    assert not written.stdout
    assert output.read_text(encoding="utf-8") == piped.stdout
    conflict = exporter_cli(*args, source)
    assert conflict.returncode == 1
    assert not conflict.stdout
    assert "separate from the schema source" in conflict.stderr
    assert source.read_text(encoding="utf-8") == original


@pytest.mark.ported("replay.goose")
def test_table_discovery_and_export_use_the_same_build(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root = tmp_path / DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value
    table = root / "Data/Balance/IndexableMonsterMods.datc64"
    table.parent.mkdir(parents=True)
    write_bytes(table, struct.pack("<6i", 1, 5, 8, 2, 12, 15) + DAT_FILE_MAGIC_NUMBER)
    name = "IndexableMonsterMods"
    found = exporter_cli("table", "find", name)
    assert found.returncode == 0
    assert found.stdout.strip() == f"{name}.dat"
    for extra in ((), ("--patch", DEFAULT_BUILD.value), ("--data-dir", root)):
        result = exporter_cli("table", "export", name, "--objects", *extra)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)[0]["data"] == [
            {"Index": 5, "ModsRow": 8, "Unknown0": 2, "Unknown1": 12, "Unknown2": 15}
        ]

    old = "0.5.5.10"
    no_match = exporter_cli("table", "find", name, "--patch", old)
    assert no_match.returncode == 0
    assert not no_match.stdout
    args = ("table", "export", name, "--data-dir", root)
    result = exporter_cli(*args, "--patch", old)
    assert result.returncode == 1
    assert f"Requested build {old}, folder identifies {DEFAULT_BUILD.value}" in result.stderr


@pytest.mark.ported("replay.goose")
def test_table_export_checks_a_renamed_cache_manifest_before_writing(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root = tmp_path / "local-client"
    table = root / "Data/Balance/GrantedEffects.datc64"
    table.parent.mkdir(parents=True)
    write_bytes(table, bytes(4) + DAT_FILE_MAGIC_NUMBER)
    manifest = root / "manifest.json"
    write_text(manifest, json.dumps({"patch": "0.5.5.10", "files": {}, "tables": {}}))

    args = ("table", "export", "GrantedEffects", "--data-dir", root, "--objects")
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    assert "Unknown7" not in json.loads(result.stdout)[0]["header"]
    target = tmp_path / "keep.json"
    write_text(target, "previous export")
    conflict = exporter_cli(*args, "--patch", "1.0.0.1", "-o", target)
    assert conflict.returncode == 1
    assert "cache contains 0.5.5.10" in conflict.stderr
    assert target.read_text() == "previous export"
    write_text(manifest, "[]")
    invalid = exporter_cli(*args)
    assert invalid.returncode == 1
    assert "Invalid patch manifest" in invalid.stderr


@pytest.mark.parametrize(
    ("selection", "repair"),
    [
        pytest.param((), (DEFAULT_BUILD.value,), id="default-poe2"),
        pytest.param(
            ("--patch", "3.2.1", "--game", "1"), ("3.2.1", "--game", "1"), id="explicit-poe1"
        ),
    ],
)
@pytest.mark.ported("replay.goose")
def test_offline_check_suggests_repairs_for_the_selected_build_and_tables(
    exporter_cli: ExporterCli,
    tmp_path: Path,
    selection: tuple[str, ...],
    repair: tuple[str, ...],
) -> None:
    cache = tmp_path / "custom root"
    options = ["--cache-dir", str(cache), "--table", "Stats", "--table", "ItemClasses"]
    check = exporter_cli("build", "verify", *selection, *options)
    assert check.returncode == 1
    assert not check.stdout
    assert shlex.split(check.stderr.splitlines()[-1]) == [
        "pypoe",
        "build",
        "download",
        "--patch",
        *repair,
        *options,
    ]
    assert not cache.exists()


def test_image_workspace_is_never_an_input_source(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.export.catalog import BuilderCommand
    from pypoe.wiki.poe2 import parser as poe2_parser

    get_poe2_data_path = cast(
        "Callable[[str | os.PathLike[str] | None, BuilderOptions | None], str]",
        attr(poe2_parser, "_get_poe2_data_path"),
    )

    selected = tmp_path / DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value
    (selected / "Data" / "Balance").mkdir(parents=True)
    images = tmp_path / "images"
    captured: list[Path] = []

    def spy(self: object, workspace: str | os.PathLike[str], args: BuilderOptions) -> None:
        # Even a workspace that looks like a complete loose install cannot
        # override a build selected independently of the destination.
        del self
        (Path(workspace) / "Data" / "Balance").mkdir(parents=True)
        captured.append(Path(get_poe2_data_path(workspace, args)))
        raise ValueError("probe complete")

    monkeypatch.setattr(BuilderCommand, "open", spy)
    result = exporter_cli("item", "export", "Crude Bow", "--images-dir", images)
    assert result.returncode == 1
    assert "probe complete" in result.stderr
    assert captured == [selected]
    assert not images.exists()


@pytest.mark.parametrize(
    "route",
    [
        ("item", "find", "Bow"),
        ("gem", "find", "Ice"),
        ("item", "export", "Crude Bow"),
        ("gem", "export", "Ice Nova"),
        ("gem", "inspect", "Ice Nova"),
        ("gem", "check"),
        ("gem", "package", "--output-dir", "package", "Ice Nova"),
    ],
)
@pytest.mark.ported("validation.goose")
def test_local_commands_do_not_hide_an_explicit_missing_game_root(
    exporter_cli: ExporterCli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: tuple[str, ...],
) -> None:
    missing = tmp_path / "configured-missing"
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(missing))
    result = exporter_cli(*route)
    assert result.returncode == 1
    assert str(missing) in result.stderr
    assert not result.stdout
    assert not (tmp_path / "package").exists()


@pytest.mark.ported("local_client.goose")
def test_tag_module_escapes_keys_and_omits_empty_labels(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    table("Tags", "QiQ24x", ("default", 0, ""), ("gem-tag", 0, "L'éclat"))
    result = exporter_cli("module", "export", "tags", "--data-dir", root, "--quiet")
    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "local data = {\n\tdefault = {},\n\t['gem-tag'] = {\n"
        "\t\tname = 'L\\'éclat',\n\t},\n}\nreturn data\n"
    )


@pytest.mark.ported("replay.goose")
def test_ascendancy_lua_lines(poe2_tables: PoeTables, exporter_cli: ExporterCli) -> None:
    root, table = poe2_tables
    table("Ascendancy", "Q36xQQ105x", ("Ranger1", "Deadeye", 'Aim "true".\n  Always.'))
    result = exporter_cli(
        "ascendancy", "export", "Deadeye", "--format", "lua", "--data-dir", root, "--quiet"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        'return {\n    ["name"] = "Deadeye",\n'
        "    [\"flavour_text\"] = \"''Aim \\034true\\034.<br>Always.''\",\n}\n"
    )
