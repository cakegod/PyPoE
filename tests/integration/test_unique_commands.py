"""Exercise the public unique routes through PyPoE's real CLI runner."""

import errno
import json
from pathlib import Path
from typing import IO, TYPE_CHECKING, cast

import pytest

from pypoe import resources
from pypoe.wiki.contract import unique_export, unique_find
from pypoe.wiki.poe2 import uniques
from tests.conftest import write_bytes, write_text
lazy from tests._exchange import Command
lazy from tests._native import Native

lazy from ._typing import ExporterCli

if TYPE_CHECKING:
    from collections.abc import Callable

_USAGE_ERROR = 2
_EXPECTED_ITEM_PAGES = 2


@pytest.mark.shared_cli
def test_find_and_print_share_the_offline_source(exporter_cli: ExporterCli, tmp_path: Path) -> None:
    bad = tmp_path / "bad.conf"
    write_text(bad, "[Config", encoding="utf-8")
    found = exporter_cli("--config", bad, *unique_find("hail").argv)
    assert found.returncode == 0
    assert not found.stderr
    assert found.stdout == "Spinehail\nWidowhail\n"
    exported = exporter_cli(*unique_export("Widowhail").argv)
    assert exported.returncode == 0
    assert not exported.stderr
    assert "|base_item = Crude Bow" in exported.stdout
    assert exporter_cli("unique", "export", "-o", "-", "Widowhail").stdout == exported.stdout
    target = tmp_path / "my drafts" / "Widowhail.wiki"
    saved = exporter_cli(*unique_export("Widowhail", output=target).argv)
    assert saved.returncode == 0
    assert not saved.stdout
    assert str(target) in saved.stderr
    assert target.read_text(encoding="utf-8") == exported.stdout


@pytest.mark.shared_cli
def test_aliases_are_searchable_but_never_extra_drafts(exporter_cli: ExporterCli) -> None:
    source = uniques.UniquesParser(None)
    assert set(exporter_cli(*unique_find("").argv).stdout.splitlines()) == source.names
    for alias, current in source.aliases.items():
        result = exporter_cli(*unique_find(alias).argv)
        assert result.returncode == 0
        assert result.stdout.splitlines().count(current) == 1
    assert exporter_cli(*unique_find("vowofnoama").argv).stdout == "Vow of Naoma\n"
    result = exporter_cli("unique", "export", "Vow of Noama", "Vow of Naoma")
    assert result.returncode == 0
    assert result.stdout.count("{{Item") == 1
    assert "|name = Vow of Naoma" in result.stdout


@pytest.mark.shared_cli
def test_missing_source_and_failed_exact_selection_are_not_empty_searches(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    empty = exporter_cli(*unique_find("no-such-item-999").argv)
    assert empty.returncode == 0
    assert not empty.stdout
    assert not empty.stderr
    missing = exporter_cli(*unique_find("hail", snapshot=tmp_path / "missing.json").argv)
    assert missing.returncode == 1
    assert not missing.stdout
    assert "missing.json" in missing.stderr
    split = exporter_cli("unique", "export", "Vow", "of", "Naoma")
    assert split.returncode == 1
    assert not split.stdout
    assert "pypoe unique find" in split.stderr
    partial = exporter_cli("unique", "export", "Widowhail", "Widwhail")
    assert partial.returncode == 1
    assert not partial.stdout


@pytest.mark.shared_cli
def test_dash_prefixed_operands_are_data_not_flags(exporter_cli: ExporterCli) -> None:
    source = Path("-custom.json")
    rows = [{"name": name, "base_item": "Bow", "class_id": "Bow"} for name in ("--all", "Other")]
    write_text(source, json.dumps({"uniques": rows}), encoding="utf-8")
    assert exporter_cli(*unique_find("--all", snapshot=source).argv).stdout == "--all\n"
    target = Path("-draft")
    saved = exporter_cli(*unique_export("--all", snapshot=source, output=target).argv)
    assert saved.returncode == 0
    assert not saved.stdout
    text = target.read_text(encoding="utf-8")
    assert "|name = --all" in text
    assert "Other" not in text


@pytest.mark.parametrize(
    "arguments",
    [
        ("find", "two", "words"),
        ("find", "--unique-snapshot", "absent", "--unique-snapshot=other"),
        ("export",),
        ("export", "  "),
        ("export", "Widowhail", "--all"),
        ("export", "Widowhail", "-o", "draft", "--output-dir", "folder"),
        ("export", "Widowhail", "-odraft", "--output=other"),
        ("export", "Widowhail", "--format", "unknown"),
        ("export", "Widowhail", "--snapshot", "absent"),
        ("export", "Widowhail", "--split"),
    ],
)
@pytest.mark.shared_cli
def test_invalid_arguments_never_open_a_snapshot(
    exporter_cli: ExporterCli, arguments: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        del args, kwargs
        pytest.fail("A usage error reached the data reader")

    monkeypatch.setattr(uniques, "UniquesParser", unexpected)
    result = exporter_cli("unique", *arguments)
    assert result.returncode == _USAGE_ERROR
    assert result.stderr
    assert not result.stdout


@pytest.mark.parametrize("custom", [False, True])
@pytest.mark.parametrize("alias", ["same", "symlink", "hardlink"])
@pytest.mark.shared_cli
def test_public_export_protects_the_snapshot_even_through_aliases(
    exporter_cli: ExporterCli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    custom: bool,
    alias: str,
) -> None:
    source = tmp_path / ("source.json" if custom else "pypoe/resources/poe2/poe2db_uniques.json")
    source.parent.mkdir(parents=True, exist_ok=True)
    original = resources.UNIQUE_SNAPSHOT.read_bytes()
    write_bytes(source, original)
    options = ["--unique-snapshot", source] if custom else []
    if not custom:
        monkeypatch.setattr(resources, "UNIQUE_SNAPSHOT", source)
    target = tmp_path / "draft"
    if alias == "same":
        target = source
    elif alias == "symlink":
        target.symlink_to(source)
    else:
        target.hardlink_to(source)
    result = exporter_cli("unique", "export", "Widowhail", *options, "-o", target)
    assert result.returncode == 1
    assert "separate from the unique snapshot" in result.stderr
    assert target.samefile(source)
    assert target.read_bytes() == original


@pytest.mark.shared_native
@pytest.mark.usefixtures("filesystem_fault")
def test_save_refuses_new_and_existing_collisions(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "draft"
    request = unique_export("Widowhail", output=target)
    link = Path.hardlink_to

    def racing_link(path: Path, temporary: Path) -> None:
        write_bytes(path, b"manual edits")
        link(path, temporary)

    monkeypatch.setattr(Path, "hardlink_to", racing_link)
    for _ in range(2):
        result = exporter_cli(*request.argv)
        assert result.returncode == 1
        assert "already exists" in result.stderr
        assert not result.stdout
        assert target.read_bytes() == b"manual edits"
        assert not list(tmp_path.glob("*.part"))


@pytest.mark.shared_cli
def test_multiple_lua_modules_need_a_fresh_directory(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    args = ("unique", "export", "--format", "lua", "Widowhail", "Agnar")
    rejected = exporter_cli(*args)
    assert rejected.returncode == 1
    assert "--output-dir" in rejected.stderr
    assert not rejected.stdout
    folder = tmp_path / "modules"
    result = exporter_cli(*args, "--output-dir", folder)
    assert result.returncode == 0
    assert not result.stdout
    assert {file.name for file in folder.iterdir()} == {"unique_Widowhail.lua", "unique_Agnar.lua"}
    assert exporter_cli(*args, "--output-dir", folder).returncode == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("filesystem_fault")
def test_disk_full_does_not_leave_partial_drafts(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "drafts"
    open_file = Path.open

    def stop_after_first(
        path: Path, mode: str = "r", *args: object, **kwargs: object
    ) -> IO[str] | IO[bytes]:
        if mode == "x" and path.suffix == ".txt" and any(path.parent.glob("*.txt")):
            raise OSError(errno.ENOSPC, "No space left on device")
        opener = cast("Callable[..., IO[str] | IO[bytes]]", open_file)
        return opener(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", stop_after_first)
    result = exporter_cli("unique", "export", "--output-dir", folder, "Widowhail", "Agnar")
    assert result.returncode == 1
    assert not result.stdout
    assert "Export incomplete" in result.stderr
    assert str(folder) in result.stderr
    assert "No space left" in result.stderr
    assert not folder.exists()
    assert not list(tmp_path.glob(".pypoe-*"))


@pytest.mark.obsolete(
    "Goose uses renameat2 with RENAME_NOREPLACE instead of Python hard links. Unsupported atomic publication is covered by native faults"
)
def test_save_refuses_unsafe_fallback_on_filesystems_without_links(
    exporter_cli: ExporterCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unsupported(*_: object) -> None:
        raise OSError(errno.ENOTSUP, "not supported")

    monkeypatch.setattr(Path, "hardlink_to", unsupported)
    target = tmp_path / "draft"
    result = exporter_cli(*unique_export("Widowhail", output=target).argv)
    assert result.returncode == 1
    assert "supports hard links" in result.stderr
    assert not result.stdout
    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.shared_cli
def test_review_notes_survive_quiet_exports_without_becoming_wikitext(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    source = tmp_path / "source.json"
    rows: list[dict[str, str]] = [
        {"name": str(name), "base_item": "Bow", "class_id": "Bow"} for name in ("Test", "Other")
    ]
    rows[0]["review_note"] = "Épreuve\nReview B\r\x1b[2J"
    write_text(source, json.dumps({"uniques": rows}))
    options = ["--unique-snapshot", source, "--quiet"]
    printed = exporter_cli("unique", "export", "--all", *options)
    assert printed.returncode == 0
    assert printed.stdout.count("{{Item") == _EXPECTED_ITEM_PAGES
    assert "Épreuve" not in printed.stdout
    [line] = printed.stderr.splitlines()
    assert "Test" in line
    assert r"Épreuve\nReview B\r\x1b[2J" in line
    folder = tmp_path / "drafts"
    saved = exporter_cli("unique", "export", "Test", "--output-dir", folder, *options)
    assert saved.returncode == 0
    assert "Épreuve" in saved.stderr
    [draft] = folder.iterdir()
    assert draft.stem.endswith(" - review")
    assert "Épreuve" not in draft.read_text()


@pytest.mark.shared_cli
def test_invalid_review_note_is_not_silently_discarded(
    exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    source = tmp_path / "invalid.json"
    row: dict[str, object] = {
        "name": "Test",
        "base_item": "Bow",
        "class_id": "Bow",
        "review_note": [],
    }
    write_text(source, json.dumps({"uniques": [row]}))
    result = exporter_cli("unique", "export", "Test", "--unique-snapshot", source)
    assert result.returncode == 1
    assert "review_note" in result.stderr
    assert not result.stdout


@pytest.mark.shared_cli
def test_source_protection_precedes_name_lookup(exporter_cli: ExporterCli, tmp_path: Path) -> None:
    source = tmp_path / "snapshot.json"
    original = resources.UNIQUE_SNAPSHOT.read_bytes()
    write_bytes(source, original)
    result = exporter_cli("unique", "export", "Unknown", "--unique-snapshot", source, "-o", source)
    assert result.returncode == 1
    assert "separate from the unique snapshot" in result.stderr
    assert source.read_bytes() == original


@pytest.fixture
def filesystem_fault(
    native: Native | None, command_io: Command, request: pytest.FixtureRequest
) -> None:
    if native is None:
        return

    def fault(name: str, args: list[object], kwargs: dict[str, object]) -> object:
        del args, kwargs
        raise AssertionError(f"Unexpected I/O request: {name}")

    command_io.options["fault"] = "collision" if "collision" in request.node.name else "disk-full"
    command_io.service = fault
