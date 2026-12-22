"""Editor workflows should be safe even on the first run."""

import io
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, NoReturn, Protocol, cast
lazy import argparse

import pytest

from pypoe.cli import guide
from pypoe.cli.commands import data
from pypoe.cli.frontend import main_cli
from pypoe.game.source import fetch
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.support.paths import DEFAULT_CACHE_POE2
from tests.conftest import CliResult, write_bytes, write_text
lazy from tests._exchange import Command
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


class GuideOutput(NamedTuple):
    out: str
    err: str


class Catalogue(Protocol):
    def __call__(self, *names: str, aliases: Mapping[str, str] | None = None) -> None: ...


@pytest.fixture
def start(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    native_cli: Path | None,
) -> Callable[..., GuideOutput]:
    def run(answers: str, *options: str) -> GuideOutput:
        monkeypatch.setattr(sys, "stdin", io.StringIO(answers))
        snapshot = tmp_path / "uniques.json"
        if native_cli is not None and snapshot.exists():
            options = (*options, "--unique-snapshot", str(snapshot))
        result = exporter_cli("start", *options)
        assert result.returncode == 0, result.stderr
        return GuideOutput(result.stdout, result.stderr)

    return run


@pytest.mark.shared_cli
def test_defaults_make_an_offline_draft_without_overwriting(
    start: Callable[..., GuideOutput],
) -> None:
    draft = Path("Widowhail.wiki")
    write_text(draft, "custom edits")
    result = start("\n\n\n")
    assert draft.read_text(encoding="utf-8") == "custom edits"
    assert not result.out
    copy = Path("Widowhail (2).wiki")
    assert "|name = Widowhail" in copy.read_text(encoding="utf-8")
    assert str(copy.absolute()) in result.err
    assert "pypoe unique export Widowhail" in result.err


@pytest.fixture
def unique_catalogue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Catalogue:
    from pypoe import resources

    def install(*names: str, aliases: Mapping[str, str] | None = None) -> None:
        path = tmp_path / "uniques.json"
        rows = [{"name": name, "base_item": "Crude Bow", "class_id": "Bow"} for name in names]
        write_text(path, json.dumps({"uniques": rows, "aliases": aliases or {}}), encoding="utf-8")
        monkeypatch.setattr(resources, "UNIQUE_SNAPSHOT", path)

    return install


@pytest.mark.parametrize("query", ["Old Relic", "old re", "relic"])
@pytest.mark.shared_cli
def test_guide_resolves_old_names_to_one_current_draft(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue, query: str
) -> None:
    unique_catalogue("New Relic", aliases={"Old Relic": "New Relic"})
    result = start(f"1\n{query}\n\n")
    assert "Selected New Relic" in result.err
    assert "Pick a number" not in result.err
    assert "Search again" not in result.err
    assert "New Relic" in result.err.partition("Print this draft again with ")[2]
    assert [path.name for path in Path.cwd().glob("*.wiki")] == ["New Relic.wiki"]
    assert "|name = New Relic" in Path("New Relic.wiki").read_text(encoding="utf-8")


@pytest.mark.shared_cli
def test_guide_lists_each_renamed_match_once_before_a_numbered_choice(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue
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


@pytest.mark.shared_cli
def test_select_number_fix_typo_and_choose_another_file(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue
) -> None:
    # The second match is part of this scripted dialogue, not the live catalogue's order.
    unique_catalogue("Against the Darkness", "Belly of the Beast", "Widowhail")
    existing = Path("notes.txt")
    write_text(existing, "do not replace")
    result = start('bad\n1\nwidwhail\nthe\n2\nnotes.txt\n"my drafts/result.wiki"\n')
    assert "Did you mean Widowhail?" in result.err
    assert "already exists" in result.err
    assert existing.read_text(encoding="utf-8") == "do not replace"
    assert "|name = Belly of the Beast" in Path("my drafts/result.wiki").read_text(encoding="utf-8")


@pytest.mark.parametrize("answers", ["", "q\n", "1\nq\n", "1\nWidowhail\n", "1\nWidowhail\nq\n"])
@pytest.mark.shared_cli
def test_quit_or_end_of_input_cancels_the_draft(
    start: Callable[..., GuideOutput], answers: str
) -> None:
    result = start(answers)
    assert not result.out
    assert "Cancelled" in result.err
    assert not list(Path.cwd().glob("*.wiki"))


@pytest.mark.shared_cli
def test_decline_download_and_print_offline_instead(
    start: Callable[..., GuideOutput], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(**kwargs: object) -> NoReturn:
        del kwargs
        raise FileNotFoundError

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    result = start("3\n\n1\nWidowhail\n-\n")
    assert DEFAULT_BUILD.value in result.err
    assert "Download skipped" in result.err
    assert result.out.startswith("{{Item\n")
    assert "Widowhail" in result.out
    assert not Path(".cache").exists()


@pytest.mark.parametrize("ambiguous_mode", [0, 1])
@pytest.mark.shared_cli
def test_partial_name_prompts_only_when_another_item_matches(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue, ambiguous_mode: int
) -> None:
    ambiguous = bool(ambiguous_mode)
    unique_catalogue("Widowhail", "Spinehail" if ambiguous else "Andvarius")
    result = start("1\nhail\n" + ("Widowhail\n" if ambiguous else "") + "-\n")
    assert ("Pick a number" in result.err) is ambiguous
    assert "|name = Widowhail" in result.out
    assert "Spinehail" not in result.out
    assert not list(Path.cwd().glob("*.wiki"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("guide_backend")
def test_guide_asks_before_selecting_a_literal_substring_over_a_full_gem_name(
    start: Callable[..., GuideOutput], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def names(*_: object) -> set[str]:
        return {"Bleed I", "Bleeding Concoction"}

    monkeypatch.setattr(data, "available_names", names)
    options = ("--data-dir", str(tmp_path), "--patch", DEFAULT_BUILD.value)
    result = start("3\nBleedI\nq\n", *options)
    assert "  1  Bleed I\n  2  Bleeding Concoction\n" in result.err
    assert "Selected" not in result.err
    assert "Selected Bleed I\n" in start("3\nBleedI\n1\nq\n", *options).err


@pytest.mark.shared_native
@pytest.mark.usefixtures("guide_backend")
def test_explicit_download_pins_search_and_gem_export(
    start: Callable[..., GuideOutput], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []

    def missing(**kwargs: object) -> NoReturn:
        del kwargs
        raise FileNotFoundError

    def execute(args: object) -> int:
        calls.append(args)
        return 0

    def fake_fetch(request: fetch.FetchRequest, **_: object) -> int:
        return execute(request)

    def search(kind: str, args: argparse.Namespace) -> set[str]:
        assert kind == "gems"
        assert cast("object", args.patch) == DEFAULT_BUILD
        return {"Ice Nova"}

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    monkeypatch.setattr(fetch, "fetch", fake_fetch)
    monkeypatch.setattr("pypoe.cli.frontend.main_cli", execute)
    monkeypatch.setattr(data, "available_names", search)
    assert start("3\nyes\nice\n\n") is not None
    expected_calls = 2
    assert len(calls) == expected_calls
    download, export = calls
    assert download == fetch.FetchRequest(
        fetch.FetchGame.POE2,
        DEFAULT_BUILD,
        DEFAULT_CACHE_POE2.absolute(),
        None,
        fetch.FetchMode.REUSE,
    )
    assert isinstance(export, list)
    assert export[:4] == ["gem", "export", "--patch", DEFAULT_BUILD.value]
    assert export[-4:] == ["-o", str(Path.cwd() / "Ice Nova.wiki"), "--", "Ice Nova"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("guide_backend")
def test_an_interrupted_download_offers_to_resume_before_search(
    start: Callable[..., GuideOutput], monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = DEFAULT_CACHE_POE2 / DEFAULT_BUILD.value / "Bundles2"
    cache.mkdir(parents=True)
    write_bytes(cache / "_.index.bin", b"index only")
    calls: list[object] = []

    def execute(args: object) -> int:
        calls.append(args)
        return 0

    def fake_fetch(request: fetch.FetchRequest, **_: object) -> int:
        return execute(request)

    def names(*args: object) -> set[str]:
        del args
        return {"Crude Bow"}

    monkeypatch.setattr(fetch, "fetch", fake_fetch)
    monkeypatch.setattr("pypoe.cli.frontend.main_cli", execute)
    monkeypatch.setattr(data, "available_names", names)
    assert "Resume downloading" in start("2\nn\nq\n").err
    assert not calls
    assert start("2\ny\n\n-\n") is not None
    assert isinstance(calls[0], fetch.FetchRequest)
    assert calls[0].patch == DEFAULT_BUILD
    assert calls[0].mode == fetch.FetchMode.REUSE
    assert isinstance(calls[1], list)
    assert calls[1][:2] == ["item", "export"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("guide_backend")
def test_checkout_relative_partial_cache_offers_resume(
    start: Callable[..., GuideOutput], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.game.source import discovery

    checkout = tmp_path / "checkout"
    monkeypatch.setattr(discovery, "DIR", str(checkout / "PyPoE"))
    monkeypatch.setattr(guide, "DIR", str(checkout / "PyPoE"))
    cache = checkout / ".cache/pypoe2" / DEFAULT_BUILD.value
    (cache / "Bundles2").mkdir(parents=True)
    write_bytes(cache / "Bundles2/_.index.bin", b"index only")
    calls: list[object] = []

    def execute(args: object) -> int:
        calls.append(args)
        return 0

    def fake_fetch(request: fetch.FetchRequest, **_: object) -> int:
        return execute(request)

    def names(*args: object) -> set[str]:
        del args
        return {"Crude Bow"}

    monkeypatch.setattr(fetch, "fetch", fake_fetch)
    monkeypatch.setattr("pypoe.cli.frontend.main_cli", execute)
    monkeypatch.setattr(data, "available_names", names)
    result = start("2\nn\nq\n")
    assert "Resume downloading" in result.err
    assert str(cache) in result.err
    assert not calls


@pytest.mark.parametrize("interactive_mode", [0, 1])
@pytest.mark.shared_native
def test_bare_command_only_prompts_in_a_terminal(
    native: Native | None,
    interactive_mode: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    interactive = bool(interactive_mode)
    monkeypatch.setattr(sys, "argv", ["pypoe"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("q\n"))
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: interactive)
    assert main_cli() == 0
    result = capsys.readouterr()
    assert ("Choose 1-3" in result.err) is interactive
    assert ("Usage: pypoe" in result.out) is not interactive
    if native is not None:
        assert native("terminal.run", [], interactive, "q\n") == [0, result.out, result.err]


@pytest.mark.shared_cli
def test_offline_guide_never_offers_or_starts_download(
    start: Callable[..., GuideOutput], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(**kwargs: object) -> NoReturn:
        del kwargs
        raise FileNotFoundError

    def unexpected(*_args: object, **kw: object) -> NoReturn:
        del kw
        pytest.fail("unexpected download")

    monkeypatch.setattr(guide, "resolve_data_root", missing)
    monkeypatch.setattr(fetch, "fetch", unexpected)
    result = start("3\nq\n", "--offline")
    assert "disabled by --offline" in result.err
    assert "[y/N]" not in result.err


@pytest.mark.shared_cli
def test_guide_does_not_invent_a_gem_build_for_unversioned_files(
    exporter_cli: Callable[..., CliResult], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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


@pytest.mark.shared_cli
def test_guide_uses_shared_destination_parent_check(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue
) -> None:
    unique_catalogue("Widowhail")
    write_text(Path("not-a-folder"), "file")
    result = start("not-a-folder/draft.wiki\n-\n", "unique", "Widowhail")
    assert "A parent is not a folder" in result.err
    assert "|name = Widowhail" in result.out


@pytest.mark.shared_cli
def test_start_with_query_and_back_out_of_destination_without_losing_guide(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue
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


@pytest.mark.shared_cli
def test_guide_retries_a_bad_number_and_goes_back_a_page(
    start: Callable[..., GuideOutput], unique_catalogue: Catalogue
) -> None:
    unique_catalogue(*(f"Bow {index}" for index in range(1, 11)))
    result = start("\n4\nback\n2\n-\n", "unique", "bow")
    assert "Matches 9-10 of 10" in result.err
    assert "Choose 1 to 2" in result.err
    assert "|name = Bow 2" in result.out


@pytest.mark.shared_cli
def test_back_from_lookup_changes_resource_and_folder_uses_fresh_name(
    start: Callable[..., GuideOutput],
) -> None:
    folder = Path("my drafts")
    folder.mkdir()
    original = folder / "Widowhail.wiki"
    write_text(original, "manual edits")
    result = start("1\nback\n1\n\n'my drafts'\n")
    assert original.read_text() == "manual edits"
    assert (folder / "Widowhail (2).wiki").is_file()
    assert not result.out


@pytest.fixture
def guide_backend(native: Native | None, command_io: Command) -> None:
    if native is None:
        return
    from argparse import Namespace

    from pypoe.cli import frontend
    from pypoe.game.source.builds import PatchVersion

    def serve(name: str, args: list[object], kwargs: dict[str, object]) -> object:
        del kwargs
        if name == "names":
            return data.available_names(str(args[0]), Namespace(patch=PatchVersion(str(args[1]))))
        if name == "download":
            return fetch.fetch(
                fetch.FetchRequest(
                    fetch.FetchGame.POE2,
                    PatchVersion(str(args[0])),
                    Path(str(args[1])),
                    None,
                    fetch.FetchMode[str(args[2])],
                )
            )
        assert name == "export"
        return frontend.main_cli(cast("list[str]", args))

    command_io.options["guide"] = True
    command_io.prepare = lambda: command_io.options.update(checkout=guide.DIR)
    command_io.service = serve
