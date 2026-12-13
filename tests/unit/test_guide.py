"""Editor workflows should be safe even on the first run."""

import io
import sys
from pathlib import Path

import pytest

from PyPoE.cli import guide
from PyPoE.cli.frontend import main_cli
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2


@pytest.fixture
def start(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)

    def run(answers, *options):
        monkeypatch.setattr(sys, "stdin", io.StringIO(answers))
        assert main_cli(["start", *options]) == 0
        return capsys.readouterr()

    return run


def test_defaults_make_an_offline_draft_without_overwriting(start):
    draft = Path("Widowhail.wiki")
    draft.write_text("custom edits")
    result = start("\n\n\n")
    assert draft.read_text() == "custom edits"
    assert not result.out
    copy = Path("Widowhail (2).wiki")
    assert "|name = Widowhail" in copy.read_text(encoding="utf-8")
    assert str(copy.absolute()) in result.err
    assert "pypoe export unique Widowhail" in result.err


def test_select_number_fix_typo_and_choose_another_file(start, monkeypatch):
    # The second match is part of this scripted dialogue, not the live catalogue's order.
    names = {"Against the Darkness", "Belly of the Beast", "Widowhail"}
    monkeypatch.setattr(guide, "available_names", lambda kind, args: names)
    existing = Path("notes.txt")
    existing.write_text("do not replace")
    result = start('bad\n1\nwidwhail\nthe\n2\nnotes.txt\n"my drafts/result.wiki"\n')
    assert "Did you mean Widowhail?" in result.err
    assert "already exists" in result.err
    assert existing.read_text() == "do not replace"
    assert "|name = Belly of the Beast" in Path("my drafts/result.wiki").read_text(encoding="utf-8")


@pytest.mark.parametrize("answers", ["", "q\n", "1\nq\n", "1\nWidowhail\n", "1\nWidowhail\nq\n"])
def test_quit_or_end_of_input_cancels_the_draft(start, answers):
    result = start(answers)
    assert not result.out and "Cancelled" in result.err
    assert not list(Path.cwd().glob("*.wiki"))


def test_decline_download_and_print_offline_instead(start, monkeypatch):
    def missing(**kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    result = start("3\n\n1\nWidowhail\n-\n")
    assert DEFAULT_BUILD.value in result.err
    assert "Download skipped" in result.err
    assert result.out.startswith("{{Item\n") and "Widowhail" in result.out
    assert not Path(".cache").exists()


@pytest.mark.parametrize("ambiguous", [False, True])
def test_partial_name_prompts_only_when_another_item_matches(start, monkeypatch, ambiguous):
    names = {"Widowhail", "Spinehail"} if ambiguous else {"Widowhail", "Andvarius"}
    monkeypatch.setattr(guide, "available_names", lambda kind, args: names)
    result = start("1\nhail\n" + ("Widowhail\n" if ambiguous else "") + "-\n")
    assert ("Pick a number" in result.err) is ambiguous
    assert "|name = Widowhail" in result.out and "Spinehail" not in result.out
    assert not list(Path.cwd().glob("*.wiki"))


def test_explicit_download_pins_search_and_gem_export(start, monkeypatch):
    calls = []

    def missing(**kwargs):
        raise FileNotFoundError

    def execute(args):
        calls.append(args)
        return 0

    def search(kind, args):
        assert kind == "gems" and args.patch == DEFAULT_BUILD
        return {"Ice Nova"}

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    monkeypatch.setattr(guide, "main_cli", execute)
    monkeypatch.setattr(guide, "available_names", search)
    start("3\nyes\nice\n\n")
    download, export = calls
    assert download == ["data", "download", DEFAULT_BUILD.value]
    assert export[:4] == ["gem", "export", "--patch", DEFAULT_BUILD.value]
    assert export[-4:] == ["--text", str(Path.cwd() / "Ice Nova.wiki"), "--", "Ice Nova"]


def test_an_interrupted_download_offers_to_resume_before_search(start, monkeypatch):
    cache = DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value / "Bundles2"
    cache.mkdir(parents=True)
    (cache / "_.index.bin").write_bytes(b"index only")
    calls = []

    def execute(args):
        calls.append(args)
        return 0

    monkeypatch.setattr(guide, "main_cli", execute)
    monkeypatch.setattr(guide, "available_names", lambda *args: {"Crude Bow"})
    assert "Resume downloading" in start("2\nn\nq\n").err
    assert not calls
    start("2\ny\n\n-\n")
    assert calls[0] == ["data", "download", DEFAULT_BUILD.value]
    assert calls[1][:2] == ["export", "item"]


@pytest.mark.parametrize("interactive", [False, True])
def test_bare_command_only_prompts_in_a_terminal(interactive, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["pypoe"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("q\n"))
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: interactive)
    assert main_cli() == 0
    result = capsys.readouterr()
    assert ("Choose 1, 2 or 3" in result.err) is interactive
    assert ("Usage: pypoe" in result.out) is not interactive
