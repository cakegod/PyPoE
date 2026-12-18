"""Editor workflows should be safe even on the first run."""

import io
import json
import sys
from pathlib import Path

import pytest

from PyPoE.cli import guide
from PyPoE.cli.commands import data
from PyPoE.cli.frontend import main_cli
from PyPoE.game.source import fetch
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2


@pytest.fixture
def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)

    def run(answers, *options):
        monkeypatch.setattr(sys, "stdin", io.StringIO(answers))
        assert main_cli(["start", *options]) == 0
        return capsys.readouterr()

    return run


def test_defaults_make_an_offline_draft_without_overwriting(start) -> None:
    draft = Path("Widowhail.wiki")
    draft.write_text("custom edits")
    result = start("\n\n\n")
    assert draft.read_text() == "custom edits"
    assert not result.out
    copy = Path("Widowhail (2).wiki")
    assert "|name = Widowhail" in copy.read_text(encoding="utf-8")
    assert str(copy.absolute()) in result.err
    assert "pypoe unique export Widowhail" in result.err


@pytest.fixture
def unique_catalogue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from PyPoE.wiki.poe2 import uniques

    def install(*names, aliases=None):
        path = tmp_path / "uniques.json"
        rows = [{"name": name, "base_item": "Crude Bow", "class_id": "Bow"} for name in names]
        path.write_text(json.dumps({"uniques": rows, "aliases": aliases or {}}), encoding="utf-8")
        monkeypatch.setattr(uniques, "DATA_FILE", path)

    return install


@pytest.mark.parametrize("query", ["Old Relic", "old re", "relic"])
def test_guide_resolves_old_names_to_one_current_draft(start, unique_catalogue, query) -> None:
    unique_catalogue("New Relic", aliases={"Old Relic": "New Relic"})
    result = start(f"1\n{query}\n\n")
    assert "Selected New Relic" in result.err
    assert "Pick a number" not in result.err
    assert "Search again" not in result.err
    assert "New Relic" in result.err.partition("Print this draft again with ")[2]
    assert [path.name for path in Path.cwd().glob("*.wiki")] == ["New Relic.wiki"]
    assert "|name = New Relic" in Path("New Relic.wiki").read_text(encoding="utf-8")


def test_guide_lists_each_renamed_match_once_before_a_numbered_choice(
    start, unique_catalogue
) -> None:
    unique_catalogue(
        "First",
        "Second",
        aliases={"Old A": "First", "Old B": "First", "Old C": "Second"},
    )
    result = start("1\nold\n2\n-\n")
    assert "  1  First\n  2  Second\n" in result.err
    assert "|name = Second" in result.out
    assert not list(Path.cwd().glob("*.wiki"))


def test_select_number_fix_typo_and_choose_another_file(start, unique_catalogue) -> None:
    # The second match is part of this scripted dialogue, not the live catalogue's order.
    unique_catalogue("Against the Darkness", "Belly of the Beast", "Widowhail")
    existing = Path("notes.txt")
    existing.write_text("do not replace")
    result = start('bad\n1\nwidwhail\nthe\n2\nnotes.txt\n"my drafts/result.wiki"\n')
    assert "Did you mean Widowhail?" in result.err
    assert "already exists" in result.err
    assert existing.read_text() == "do not replace"
    assert "|name = Belly of the Beast" in Path("my drafts/result.wiki").read_text(encoding="utf-8")


@pytest.mark.parametrize("answers", ["", "q\n", "1\nq\n", "1\nWidowhail\n", "1\nWidowhail\nq\n"])
def test_quit_or_end_of_input_cancels_the_draft(start, answers) -> None:
    result = start(answers)
    assert not result.out
    assert "Cancelled" in result.err
    assert not list(Path.cwd().glob("*.wiki"))


def test_decline_download_and_print_offline_instead(start, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(**kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    result = start("3\n\n1\nWidowhail\n-\n")
    assert DEFAULT_BUILD.value in result.err
    assert "Download skipped" in result.err
    assert result.out.startswith("{{Item\n")
    assert "Widowhail" in result.out
    assert not Path(".cache").exists()


@pytest.mark.parametrize("ambiguous", [False, True])
def test_partial_name_prompts_only_when_another_item_matches(
    start, unique_catalogue, ambiguous
) -> None:
    unique_catalogue("Widowhail", "Spinehail" if ambiguous else "Andvarius")
    result = start("1\nhail\n" + ("Widowhail\n" if ambiguous else "") + "-\n")
    assert ("Pick a number" in result.err) is ambiguous
    assert "|name = Widowhail" in result.out
    assert "Spinehail" not in result.out
    assert not list(Path.cwd().glob("*.wiki"))


def test_guide_asks_before_selecting_a_literal_substring_over_a_full_gem_name(
    start, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(data, "available_names", lambda *_: {"Bleed I", "Bleeding Concoction"})
    options = ("--data-dir", str(tmp_path), "--patch", DEFAULT_BUILD.value)
    result = start("3\nBleedI\nq\n", *options)
    assert "  1  Bleed I\n  2  Bleeding Concoction\n" in result.err
    assert "Selected" not in result.err
    assert "Selected Bleed I\n" in start("3\nBleedI\n1\nq\n", *options).err


def test_explicit_download_pins_search_and_gem_export(
    start, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def missing(**kwargs):
        raise FileNotFoundError

    def execute(args):
        calls.append(args)
        return 0

    def search(kind, args):
        assert kind == "gems"
        assert args.patch == DEFAULT_BUILD
        return {"Ice Nova"}

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    monkeypatch.setattr(fetch, "fetch", lambda request, **_: execute(request))
    monkeypatch.setattr("PyPoE.cli.frontend.main_cli", execute)
    monkeypatch.setattr(data, "available_names", search)
    start("3\nyes\nice\n\n")
    download, export = calls
    assert download == fetch.FetchRequest(
        fetch.FetchGame.POE2,
        DEFAULT_BUILD,
        DEFAULT_CACHE_POE2.absolute(),
        None,
        fetch.FetchMode.REUSE,
    )
    assert export[:4] == ["gem", "export", "--patch", DEFAULT_BUILD.value]
    assert export[-4:] == ["-o", str(Path.cwd() / "Ice Nova.wiki"), "--", "Ice Nova"]


def test_an_interrupted_download_offers_to_resume_before_search(
    start, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value / "Bundles2"
    cache.mkdir(parents=True)
    (cache / "_.index.bin").write_bytes(b"index only")
    calls = []

    def execute(args):
        calls.append(args)
        return 0

    monkeypatch.setattr(fetch, "fetch", lambda request, **_: execute(request))
    monkeypatch.setattr("PyPoE.cli.frontend.main_cli", execute)
    monkeypatch.setattr(data, "available_names", lambda *args: {"Crude Bow"})
    assert "Resume downloading" in start("2\nn\nq\n").err
    assert not calls
    start("2\ny\n\n-\n")
    assert calls[0].patch == DEFAULT_BUILD
    assert calls[0].mode == fetch.FetchMode.REUSE
    assert calls[1][:2] == ["item", "export"]


def test_checkout_relative_partial_cache_offers_resume(
    start, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyPoE.game.source import discovery

    checkout = tmp_path / "checkout"
    monkeypatch.setattr(discovery, "DIR", str(checkout / "PyPoE"))
    monkeypatch.setattr(guide, "DIR", str(checkout / "PyPoE"))
    cache = checkout / ".cache/pypoe2" / DEFAULT_BUILD.value
    (cache / "Bundles2").mkdir(parents=True)
    (cache / "Bundles2/_.index.bin").write_bytes(b"index only")
    calls = []

    def execute(args):
        calls.append(args)
        return 0

    monkeypatch.setattr(fetch, "fetch", lambda request, **_: execute(request))
    monkeypatch.setattr("PyPoE.cli.frontend.main_cli", execute)
    monkeypatch.setattr(data, "available_names", lambda *args: {"Crude Bow"})
    result = start("2\nn\nq\n")
    assert "Resume downloading" in result.err
    assert str(cache) in result.err
    assert not calls


@pytest.mark.parametrize("interactive", [False, True])
def test_bare_command_only_prompts_in_a_terminal(
    interactive, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["pypoe"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("q\n"))
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: interactive)
    assert main_cli() == 0
    result = capsys.readouterr()
    assert ("Choose 1-3" in result.err) is interactive
    assert ("Usage: pypoe" in result.out) is not interactive


def test_offline_guide_never_offers_or_starts_download(
    start, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(**kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    monkeypatch.setattr(fetch, "fetch", lambda *_, **kw: pytest.fail("unexpected download"))
    result = start("3\nq\n", "--offline")
    assert "disabled by --offline" in result.err
    assert "[y/N]" not in result.err


def test_guide_does_not_invent_a_gem_build_for_unversioned_files(
    exporter_cli: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("3\n"))
    guided = exporter_cli("start", "--data-dir", tmp_path)
    direct = exporter_cli("gem", "export", "--data-dir", tmp_path, "Ice Nova")
    for result in (direct, guided):
        assert result.returncode == 1
        assert not result.stdout
        assert "Unknown PoE 2 build" in result.stderr
        assert "--patch BUILD" in result.stderr
        assert "Download game data now" not in result.stderr


def test_start_with_query_and_back_out_of_destination_without_losing_guide(
    start, unique_catalogue
) -> None:
    unique_catalogue("Bow", "Ring")
    direct = start("-\n", "unique", "bow")
    assert "|name = Bow" in direct.out
    assert "Choose 1" not in direct.err
    assert "Name or part" not in direct.err
    changed = start("back\nRing\n-\n", "unique", "bow")
    assert "|name = Ring" in changed.out
    assert "|name = Bow" not in changed.out
    assert not list(Path.cwd().glob("*.wiki"))


def test_guide_retries_a_bad_number_and_goes_back_a_page(start, unique_catalogue) -> None:
    unique_catalogue(*(f"Bow {index}" for index in range(1, 11)))
    result = start("\n4\nback\n2\n-\n", "unique", "bow")
    assert "Matches 9-10 of 10" in result.err
    assert "Choose 1 to 2" in result.err
    assert "|name = Bow 2" in result.out


def test_back_from_lookup_changes_resource_and_folder_uses_fresh_name(start) -> None:
    folder = Path("my drafts")
    folder.mkdir()
    original = folder / "Widowhail.wiki"
    original.write_text("manual edits")
    result = start("1\nback\n1\n\n'my drafts'\n")
    assert original.read_text() == "manual edits"
    assert (folder / "Widowhail (2).wiki").is_file()
    assert not result.out
