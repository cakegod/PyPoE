"""Public command inventory and shell-independent offline invocations."""

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast
lazy from collections.abc import Callable

import pytest

from pypoe.cli.frontend import main_cli
from pypoe.export.catalog import MODULES, RESOURCES, SELECTORS
from pypoe.wiki.contract import (
    BuildVerification,
    UniqueInvocation,
    build_verify,
    bulk_export,
    bulk_formats,
    gem_export,
    gem_find,
    gem_inspect,
    is_local_label,
    is_local_literal,
    item_export,
    item_find,
    release_preview,
    release_publish,
    table_export,
    table_find,
    unique_export,
    unique_find,
)
from tests.conftest import CliResult, write_text
lazy from pypoe.cli.arguments import CommandParser
lazy from tests._native import Native

if TYPE_CHECKING:
    from pypoe.game.source.builds import PatchVersion

_SOURCE = "--data-dir --patch"
_OUTPUT = "-o/--output --output-dir"
_PAGE = f"name* --id[] --rows:2 --all:0 {_SOURCE} {_OUTPUT} --format"
_IMAGES = "--images-dir --image-format"
_GEM = f"gem? --id {_SOURCE}"
_BUILD = "--game --cache-dir --table[] --patch"

# Local argument spellings and cardinality for the public command tree.
_ROUTES = {
    "start": f"resource? query? {_SOURCE}",
    "tui": "",
    "tui table": "--game --data-dir! --language",
    "build download": f"{_BUILD} --latest:0 --force:0",
    "build verify": _BUILD,
    "table find": "query? --game --patch",
    "unique find": "query? --unique-snapshot",
    "item find": f"query? {_SOURCE} --language",
    "gem find": f"query? {_SOURCE} --language",
    "schema generate": "source? --game --upstream:0 -o/--output",
    "item export": f"{_PAGE} --game --language --filter-id --filter-name --class[] --class-id[] --exclude-gems:0 --no-english-file-links:0 {_IMAGES}",
    "skill export": f"{_PAGE} --game --gem[] {_IMAGES}",
    "mod export": f"{_PAGE} --game --language --filter-id --domain --generation-type --game-mode",
    "passive export": f"{_PAGE} --game --language --filter-id --alternate:0 {_IMAGES}",
    "area export": f"{_PAGE} --game --language --filter-id",
    "monster export": f"{_PAGE} --game --filter-id",
    "ascendancy export": f"{_PAGE} --language {_IMAGES}",
    "mastery export": f"{_PAGE} --filter-id {_IMAGES}",
    "incursion export": f"{_PAGE} {_IMAGES}",
    "module export": f"module --game {_SOURCE} {_OUTPUT} {_IMAGES} --language",
    "map export": f"name* --all:0 --kind --series --series-id --no-english-file-links:0 {_SOURCE} {_OUTPUT} --format {_IMAGES}",
    "unique export": f"name* --all:0 --unique-snapshot {_OUTPUT} --format",
    "table export": f"files* --all:0 --format {_OUTPUT} --language --objects:0 --compact:0 --virtual-fields:0 --record-length:0 --ascii:0 --game {_SOURCE}",
    "table catalog": f"{_SOURCE} --output-dir!",
    "batch export": f"{_SOURCE} --game --wiki-titles --fail-fast:0 --output-dir",
    "gem check": f"{_SOURCE} --format -o/--output --baseline --fail-on-change:0",
    "gem inspect": f"{_GEM} --language -o/--output --article --base-revision",
    "gem export": f"{_GEM} --all:0 --effect --language {_OUTPUT}",
    "gem package": f"{_GEM} --effect --language --output-dir! --allow-download:0",
    "wiki login": "--forget:0 --game",
    "wiki compare": "--game --patch --data-dir --live:0 --login-reader:0 --wiki-snapshot --cache-file --discovery --seed-dump --allow-download:0 --state-dir --run-id --topic[] --module[] --series-id --all:0 --create:0 --marks --marks-sha256 --page[] --field[] --draft[] --mapping[] --check-existing:0",
    "wiki review": "run --diff:0 --page --approve[] --approve-all:0 --approve-marks --icon[]",
    "wiki publish": "approval --sha256! --limit --batch-size --no-input:0 --run-id",
    "wiki verify": "run --login-reader:0 --run-id",
    "wiki audit": "--game --output-dir --live:0 --login-reader:0 --wiki-snapshot --cache-file",
    "site export": "--output-dir --live:0",
    "config show": "",
    "config get": "key",
    "config set": "key value",
    "config unset": "key",
}


_ROUTE_COUNT = 40
_ROUTE_PARTS = 2
_USAGE_ERROR = 2
_POE2_GAME = 2


def _parser() -> CommandParser:
    from pypoe.cli.commands import command_tree
    from pypoe.cli.commands.terminal import launch
    from pypoe.cli.guide import start

    def guide(args: argparse.Namespace) -> int:
        return start(args, main_cli)

    return command_tree(launch=launch, guide=guide)


def _action_name(action: argparse.Action) -> str:
    return type(action).__name__


def _actions(parser: CommandParser) -> list[argparse.Action]:
    attrs = cast("dict[str, object]", vars(parser))
    actions = attrs["_actions"]
    assert isinstance(actions, list)
    return cast("list[argparse.Action]", actions)


def _option_actions(parser: CommandParser) -> dict[str, argparse.Action]:
    attrs = cast("dict[str, object]", vars(parser))
    options = attrs["_option_string_actions"]
    assert isinstance(options, dict)
    return cast("dict[str, argparse.Action]", options)


def _argument(action: argparse.Action) -> str:
    """Use argparse cardinalities, [] for repeats, ! for required flags.

    Returns:
        The argument spelling.
    """
    name = "/".join(action.option_strings) or action.dest
    if _action_name(action) == "_AppendAction":
        name += "[]"
    if action.nargs is not None:
        name += f":{action.nargs}" if isinstance(action.nargs, int) else action.nargs
    if action.required and action.option_strings:
        name += "!"
    return name


def _inventory(parser: CommandParser, path: str = "") -> dict[str, list[str]]:
    children = parser.children  # Materialize lazy arguments only in this test.
    inventory: dict[str, list[str]] = {}
    local = sorted(
        _argument(action)
        for action in _actions(parser)
        if _action_name(action) != "_SubParsersAction"
        and not (
            path
            and action.help == argparse.SUPPRESS
            and action.dest in {"help", "config", "debug", "quiet", "mem", "offline"}
        )
    )
    if not path or callable(cast("object", parser.get_default("func"))):
        inventory[path or "pypoe"] = local
    else:
        assert children, f"Unclassified command group or missing handler: {path}"
        assert not local, f"Unclassified command group or missing handler: {path}"
    for name, child in children.items():
        inventory.update(_inventory(child, f"{path} {name}".strip()))
    return inventory


@pytest.mark.ported("arguments.goose")
def test_cutover_accounts_for_every_runnable_route_and_local_argument() -> None:
    expected = {key: sorted(row.split()) for key, row in _ROUTES.items()}
    expected["pypoe"] = sorted(
        [
            "-h/--help:0",
            "--config",
            "--debug:0",
            "-q/--quiet:0",
            "--mem",
            "--offline:0",
            "-V/--version:0",
            "--completion",
        ]
    )
    assert _inventory(_parser()) == expected
    assert len(_ROUTES) == _ROUTE_COUNT
    assert all(
        len(route.split()) == _ROUTE_PARTS for route in _ROUTES if route not in {"start", "tui"}
    )


@pytest.mark.parametrize(
    ("route", "flag", "choices", "default"),
    [
        ("unique export", "--format", ("wikitext", "lua"), "wikitext"),
        ("table export", "--format", ("json", "parquet"), "json"),
        ("gem check", "--format", ("summary", "json"), "summary"),
        ("map export", "--kind", ("item", "series", "atlas"), "item"),
        ("build verify", "--game", (1, 2), 2),
        ("table find", "--game", (1, 2), 2),
        ("table export", "--language", None, None),
        ("tui table", "--game", (1, 2), 2),
        # None defers resolution to the terminal's saved language or English.
        ("tui table", "--language", None, None),
        ("wiki publish", "--batch-size", range(1, 51), 25),
    ],
)
@pytest.mark.ported("arguments.goose")
def test_choice_and_default_contract(
    route: str, flag: str, choices: object, default: object
) -> None:
    parser = _parser()
    for word in route.split():
        parser = parser.children[word]
    assert isinstance(parser.children, dict)
    action = _option_actions(parser)[flag]
    assert action.choices == choices
    assert cast("object", action.default) == default


@pytest.mark.parametrize(("resource", "flag"), [("item", "--class"), ("map", "--series")])
@pytest.mark.shared_cli
def test_localized_export_links_and_exclusive_name_or_id(
    resource: str,
    flag: str,
    capsys: pytest.CaptureFixture[str],
    exporter_cli: Callable[..., CliResult],
) -> None:
    parser = _parser()
    route = [resource, "export"]
    assert cast("object", parser.parse_args(route).english_file_link)
    assert not cast(
        "object", parser.parse_args([*route, "--no-english-file-links"]).english_file_link
    )
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(parser.parse_args([*route, flag, "A", f"{flag}-id=B"])))
    assert exc.value.code == _USAGE_ERROR
    assert f"argument {flag}-id: not allowed with argument {flag}" in capsys.readouterr().err
    result = exporter_cli(*route, flag, "A", f"{flag}-id=B")
    assert result.returncode == _USAGE_ERROR
    assert f"argument {flag}-id: not allowed with argument {flag}" in result.stderr


@pytest.mark.parametrize("route", _ROUTES)
@pytest.mark.shared_cli
def test_both_help_entry_points_show_the_same_command(
    route: str, exporter_cli: Callable[..., CliResult]
) -> None:
    direct = exporter_cli("help", *route.split())
    assert direct.returncode == 0
    assert direct.stdout.startswith(f"Usage: pypoe {route}")
    assert not direct.stderr
    assert exporter_cli(*route.split(), "--help") == direct


@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.shared_native("contract.bulk_export", "contract.bulk_formats")
@pytest.mark.usefixtures("check_native_calls")
def test_every_bulk_export_round_trips_through_the_local_parser(tmp_path: Path, game: int) -> None:
    parser = _parser()
    for topic, resource in RESOURCES.items():
        formats = bulk_formats(topic, game)
        if topic in SELECTORS and game in resource.games:
            assert formats == resource.formats
        if topic in {"artwork", "todo"} or game not in resource.games:
            assert not formats
        for output_format in formats:
            for module in MODULES[game] if topic == "module" else [None]:
                bundled = topic == "unique"
                job = bulk_export(
                    topic,
                    game=game,
                    format=output_format,
                    module=module,
                    language="French",
                    patch=None if bundled else "1.2",
                    data_dir=None if bundled else tmp_path,
                    output_dir=tmp_path / "drafts",
                )
                args = parser.parse_args(job.argv)
                assert cast("object", args.offline)
                assert cast("object", args.output_dir) == job.directory
                assert getattr(args, "game", game) == game
                assert ("--language" in job.argv) == (game == _POE2_GAME and resource.language)
                assert ("--data-dir" in job.argv) != bundled
                assert ("--patch" in job.argv) == (game == _POE2_GAME and not bundled)
                if topic == "gem" and game == 1:
                    assert formats == RESOURCES["item"].formats
                    assert job.report is None
                    assert job.argv[:2] == ("item", "export")
                    assert cast("object", args.item_class_id) == [
                        "Active Skill Gem",
                        "Support Skill Gem",
                    ]
                    assert not cast("object", args.all)
                    assert not cast("object", args.exclude_gems)
                if module:
                    assert cast("object", args.module) == module


@pytest.mark.shared_native("contract.bulk_export")
@pytest.mark.usefixtures("check_native_calls")
def test_bulk_export_uses_exact_local_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    export = bulk_export(
        "gem", game=2, patch="1.2", data_dir="my client", output_dir="--drafts", language="French"
    )
    args = _parser().parse_args(export.argv)
    assert cast("object", args.all)
    assert cast("object", args.offline)
    assert cast("object", args.language) == "French"
    assert cast("PatchVersion", args.patch).value == "1.2"
    assert cast("object", args.data_dir) == str(tmp_path / "my client")
    assert cast("object", args.output_dir) == export.directory == tmp_path / "--drafts"


@pytest.mark.parametrize(
    "invoke",
    [
        lambda: bulk_export(
            game=1,
            topic="ascendancy",
            patch="1.2",
            language="English",
            data_dir=".",
            output_dir="x",
        ),
        lambda: bulk_export(
            topic="gem",
            game=2,
            patch="1.2",
            language="English",
            data_dir=".",
            output_dir="x",
            format="lua",
        ),
        lambda: bulk_export(
            topic="item",
            game=2,
            patch="1.2",
            language="English",
            data_dir=".",
            output_dir="x",
            format="zip",
        ),
        lambda: bulk_export(
            topic="publish", game=2, patch="1.2", language="English", data_dir=".", output_dir="x"
        ),
        lambda: bulk_export(
            topic="gem", game=2, patch="newest", language="English", data_dir=".", output_dir="x"
        ),
        lambda: bulk_export(
            topic="gem", game=2, patch="1.2", language="?", data_dir=".", output_dir="x"
        ),
        lambda: bulk_export(
            topic="gem",
            game=2,
            patch="1.2",
            language="English",
            data_dir="https://example.com",
            output_dir="x",
        ),
        lambda: bulk_export(
            topic="gem",
            game=2,
            patch="1.2",
            language="English",
            data_dir=".",
            output_dir="//example.com/share",
        ),
        lambda: bulk_export(
            topic="gem", game=2, patch="1.2", language="English", data_dir=".", output_dir="-"
        ),
        lambda: bulk_export(
            topic="gem", game=2, patch="1.2", language="English", data_dir=".", output_dir=""
        ),
    ],
)
@pytest.mark.shared_native("contract.bulk_export")
@pytest.mark.usefixtures("check_native_calls")
def test_bulk_export_refuses_invalid_sources_or_destinations(
    invoke: Callable[[], object],
) -> None:
    with pytest.raises(ValueError, match=r".+"):
        pytest.fail(str(invoke()))


@pytest.mark.shared_native("contract.release_preview", "contract.release_publish")
@pytest.mark.usefixtures("check_native_calls")
def test_release_preview_pins_local_paths_and_needs_an_explicit_wiki_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    request = release_preview(
        "gem",
        patch="1.0.0.2.8",
        data_dir="my client",
        state_dir="plans",
        snapshot="--pages.jsonl.gz",
        create=True,
        reviewed="approved changes.jsonl",
        reviewed_sha256="b" * 64,
    )
    args = _parser().parse_args(request.argv)
    assert cast("object", args.snapshot) == tmp_path / "--pages.jsonl.gz"
    assert cast("object", args.marks) == tmp_path / "approved changes.jsonl"
    assert cast("object", args.marks_sha256) == "b" * 64
    assert cast("object", args.data_dir) == str(tmp_path / "my client")
    assert cast("object", args.offline)
    assert cast("object", args.create)
    assert not cast("object", args.live)
    assert cast("object", args.action) == "compare"
    assert (
        request.report
        == tmp_path
        / "plans"
        / cast("PatchVersion", args.patch).value
        / cast("str", args.run_id)
        / "report.json"
    )
    assert not request.directory.exists()
    live = release_preview(
        "gem", patch="1.2", data_dir="data", state_dir="plans", live=True, cache_file="pages.db"
    )
    assert "--live" in live.argv
    assert "--offline" not in live.argv
    publish = release_publish(
        live, approval=live.directory / "--approved.json", digest="a" * 64, limit=1, create=False
    )
    assert publish.argv[:2] == ("wiki", "publish")
    assert "--no-input" in publish.argv
    assert publish.directory.parent == live.directory.parent
    assert publish.directory != live.directory
    parsed = _parser().parse_args(publish.argv)
    assert cast("object", parsed.run_id) == publish.directory.name
    assert cast("object", parsed.approval) == live.directory / "--approved.json"
    assert cast("object", parsed.sha256) == "a" * 64
    assert cast("object", parsed.limit) == 1
    assert not any(
        name in publish.argv for name in ("--cache-file", "--patch", "--topic", "--create")
    )
    assert not publish.directory.exists()


@pytest.mark.parametrize(
    "invoke",
    [
        lambda: release_preview(
            topic="implicit",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            game=1,
        ),
        lambda: release_preview(
            topic="gem", patch="1.2", data_dir="client", state_dir="runs", snapshot="pages", game=3
        ),
        lambda: release_preview(
            topic="gem", patch="latest", data_dir="client", state_dir="runs", snapshot="pages"
        ),
        lambda: release_preview(
            topic="gem", patch="1.2", data_dir="", state_dir="runs", snapshot="pages"
        ),
        lambda: release_preview(
            topic="gem", patch="1.2", data_dir="client", state_dir=" ", snapshot="pages"
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="https://example.test/a",
        ),
        lambda: release_preview(
            topic="gem", patch="1.2", data_dir="client", state_dir="runs", snapshot=None
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            live=True,
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot=None,
            live=cast("bool", cast("object", "yes")),
        ),
        lambda: release_preview(
            topic="publish", patch="1.2", data_dir="client", state_dir="runs", snapshot="pages"
        ),
        lambda: release_preview(
            topic="data",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            reviewed="plan.jsonl",
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            reviewed="https://example.test/plan.jsonl",
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            cache_file="offline.db",
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            reviewed_sha256="a" * 64,
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            reviewed="approved.jsonl",
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            reviewed="approved.jsonl",
            reviewed_sha256="invalid",
        ),
        lambda: release_preview(
            topic="data",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            titles=("Page",),
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            titles=(" ",),
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            titles=cast("tuple[str, ...]", cast("object", "Spark")),
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            titles=("Spark",),
            fields=(" ",),
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            titles=("Spark",),
            fields=cast("tuple[str, ...]", cast("object", "name")),
        ),
        lambda: release_preview(
            topic="artwork",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot=None,
            live=True,
            drafts=cast("tuple[Path, ...]", cast("object", "draft.wiki")),
        ),
        lambda: release_preview(
            topic="gem",
            patch="1.2",
            data_dir="client",
            state_dir="runs",
            snapshot="pages",
            drafts=(Path("article"),),
        ),
    ],
)
@pytest.mark.shared_native("contract.release_preview")
@pytest.mark.usefixtures("check_native_calls")
def test_release_preview_rejects_an_unsafe_or_incomplete_request(
    invoke: Callable[[], object],
) -> None:
    with pytest.raises(ValueError, match=r"Choose|Invalid patch|only available"):
        pytest.fail(str(invoke()))


@pytest.mark.shared_native("contract.release_preview")
@pytest.mark.usefixtures("check_native_calls")
def test_artwork_requests_preserve_literal_titles_and_resolve_local_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="at least one"):
        pytest.fail(
            str(
                release_preview(
                    "artwork", patch="1.2", data_dir="client", state_dir="runs", live=True
                )
            )
        )
    job = release_preview(
        "artwork",
        patch="1.2",
        data_dir="client",
        state_dir="runs",
        live=True,
        titles=("--create", "--login-reader"),
        drafts=(Path("--drafts"),),
        mappings=(Path("image sources"),),
    )
    args = _parser().parse_args(job.argv)
    assert cast("object", args.page) == ["--create", "--login-reader"]
    assert not cast("object", args.create)
    assert not cast("object", args.login_reader)
    assert cast("object", args.draft) == [tmp_path / "--drafts"]
    assert cast("object", args.mapping) == [tmp_path / "image sources"]


@pytest.mark.shared_native("contract.unique_find")
@pytest.mark.usefixtures("check_native_calls")
def test_search_uses_one_literal_operand_and_no_shell_quoting() -> None:
    assert unique_find("").argv == ("unique", "find")
    assert unique_find("The Dancing Mirage").argv == ("unique", "find", "The Dancing Mirage")
    assert unique_find("--help").argv == ("unique", "find", "--", "--help")


@pytest.mark.shared_native("contract.unique_export")
@pytest.mark.usefixtures("check_native_calls")
def test_export_distinguishes_snapshot_output_and_literal_name() -> None:
    source = Path("my snapshot.json")
    target = Path("Adonia's Ego.wiki")
    request = unique_export("Adonia's Ego", snapshot=source, output=target)
    assert request.argv == (
        "unique",
        "export",
        "--unique-snapshot",
        str(source),
        "--output",
        str(target),
        "Adonia's Ego",
    )
    expected = unique_export("Widowhail")
    assert unique_export("Widowhail", output=Path("-")) == expected
    assert UniqueInvocation("export", "Widowhail", output=Path("-")) == expected
    assert unique_export("--all", output=Path("-draft")).argv == (
        "unique",
        "export",
        "--output=-draft",
        "--",
        "--all",
    )


@pytest.mark.parametrize("name", ["", " ", "\t"])
@pytest.mark.shared_native("contract.unique_export")
@pytest.mark.usefixtures("check_native_calls")
def test_empty_exact_name_cannot_widen_to_all(name: str) -> None:
    with pytest.raises(ValueError, match="one unique name"):
        pytest.fail(str(unique_export(name)))


@pytest.mark.shared_native("contract.unique_export", "contract.unique_find")
@pytest.mark.usefixtures("check_native_calls")
def test_invalid_arguments_fail_before_launch() -> None:
    with pytest.raises(ValueError, match="NUL"):
        pytest.fail(str(unique_find("bad\x00query")))
    with pytest.raises(ValueError, match="NUL"):
        pytest.fail(str(unique_export("Widowhail", output=Path("bad\x00path"))))


@pytest.mark.parametrize("flag", ["--domain", "--generation-type", "--game-mode"])
@pytest.mark.parametrize("value", ["", "   "])
@pytest.mark.shared_cli
def test_blank_mod_filters_are_rejected(
    flag: str, value: str, exporter_cli: Callable[..., CliResult]
) -> None:
    result = exporter_cli("mod", "export", "--all", flag, value)
    assert result.returncode == _USAGE_ERROR
    assert flag in result.stderr
    assert not result.stdout


@pytest.mark.ported("arguments.goose")
def test_local_file_options_expand_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    args = _parser().parse_args(["gem", "inspect", "Ice Nova", "--article", "~/article.txt"])
    assert cast("object", args.article) == tmp_path / "article.txt"
    output = _parser().parse_args(["gem", "inspect", "Ice Nova", "-o", "~/report.json"])
    assert cast("object", output.output) == tmp_path / "report.json"


@pytest.mark.shared_native
def test_existing_destinations_fail_before_export_work(
    native: Native | None,
    tmp_path: Path,
    exporter_cli: Callable[..., CliResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from argparse import Namespace

    from pypoe.cli.commands import gem_audit, gem_package, gem_review, tables
    from pypoe.table_export.plan import DatExportError

    parser = _parser

    existing = tmp_path / "report.json"
    write_text(existing, "old")
    result = exporter_cli("gem", "inspect", "Ice Nova", "-o", existing)
    assert result.returncode == 1
    assert "already exists" in result.stderr

    def no_data(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("game data read before destination check")

    monkeypatch.setattr(gem_audit, "gem_source", no_data)
    args = Namespace(output=existing, format="json", baseline=None, fail_on_change=False)
    with pytest.raises(ValueError, match="already exists"):
        pytest.fail(str(gem_audit.audit(cast("gem_audit.GemAuditArgs", cast("object", args)))))
    existing_package = tmp_path / "existing package"
    existing_package.mkdir()
    monkeypatch.setattr(gem_package, "gem_source", no_data)
    with pytest.raises(ValueError, match="Gem output already exists"):
        pytest.fail(
            str(
                gem_package.export_gem_package(
                    cast(
                        "gem_package.GemPackageArgs",
                        cast("object", Namespace(output=None, output_dir=existing_package)),
                    )
                )
            )
        )
    monkeypatch.setattr(gem_review, "gem_source", no_data)
    args = parser().parse_args(["gem", "inspect", "Ice Nova", "-o", str(existing)])
    with pytest.raises(ValueError, match="already exists"):
        pytest.fail(str(gem_review.review(cast("gem_review.GemReviewArgs", cast("object", args)))))
    fixture = Path(__file__).resolve().parents[2] / "tests/fixtures/minimal_data"
    table = parser().parse_args(
        [
            "table",
            "export",
            "ItemClasses",
            "--game",
            "1",
            "--data-dir",
            str(fixture),
            "-o",
            str(existing),
        ]
    )
    table.target = cast("object", table.output)
    with pytest.raises(DatExportError, match="already exists"):
        pytest.fail(str(tables.export_json(cast("tables.TablesArgs", cast("object", table)))))
    # Page exports still validate selected records and translations before a
    # destination conflict so semantic errors win; they never overwrite it.
    snapshot = tmp_path / "uniques.json"
    write_text(
        snapshot,
        json.dumps({"uniques": [{"name": "Test", "class_id": "Bow", "base_item": "Crude Bow"}]}),
        encoding="utf-8",
    )
    result = exporter_cli(
        "unique", "export", "--all", "--unique-snapshot", snapshot, "-o", existing
    )
    assert result.returncode == 1
    assert "already exists" in result.stderr
    assert existing.read_text() == "old"
    semantic = exporter_cli("unique", "export", "Definitely Not A Unique 999", "-o", existing)
    assert semantic.returncode == 1
    assert "No matching export" in semantic.stderr
    assert "already exists" not in semantic.stderr
    assert existing.read_text() == "old"
    if native is not None:
        for command in (
            ["gem", "audit", "-o", str(existing)],
            ["gem", "inspect", "Ice Nova", "-o", str(existing)],
            ["gem", "export", "Ice Nova", "--package", str(existing_package)],
            [
                "table",
                "export",
                "ItemClasses",
                "--game",
                "1",
                "--data-dir",
                str(fixture),
                "-o",
                str(existing),
            ],
        ):
            rejected = exporter_cli(*command)
            assert rejected.returncode == 1
            assert "already exists" in rejected.stderr


@pytest.mark.shared_native
def test_destination_policies_keep_semantic_errors_ahead_of_conflicts(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.cli.destinations import Destination
    from pypoe.table_export.plan import DatExportError

    existing = tmp_path / "report.json"
    write_text(existing, "old", encoding="utf-8")
    destination = Destination(existing, kind="file")
    with pytest.raises(ValueError, match="semantic"), destination.after_validation():
        raise ValueError("semantic")
    with pytest.raises(ValueError, match="already exists"), destination.after_validation():
        pass
    with pytest.raises(DatExportError, match="already exists"):
        Destination(existing, kind="file", error=DatExportError).check()
    assert existing.read_text(encoding="utf-8") == "old"

    fresh = tmp_path / "fresh.json"
    Destination(fresh, kind="file").check()
    stdout = Destination(None)
    assert not stdout.exists()
    stdout.check()
    with stdout.after_validation():
        pass

    blocker = tmp_path / "blocker"
    write_text(blocker, "not a folder", encoding="utf-8")
    with pytest.raises(ValueError, match="A parent is not a folder"):
        Destination(blocker / "child.json", kind="file").check()
    if native is not None:
        assert "semantic" in native.reject("destination", str(existing), "semantic")
        assert "already exists" in native.reject("destination", str(existing), "")
        assert native("destination", str(fresh), "") is True
        assert native("destination", None, "") is True
        assert "A parent is not a folder" in native.reject(
            "destination", str(blocker / "child.json"), ""
        )
        assert existing.read_text() == "old"


@pytest.mark.shared_cli
def test_existing_images_dir_does_not_mask_missing_export_data(
    tmp_path: Path, exporter_cli: Callable[..., CliResult]
) -> None:
    images = tmp_path / "images"
    images.mkdir()
    fixture = Path(__file__).resolve().parents[2] / "tests/fixtures/minimal_data"
    result = exporter_cli(
        "item",
        "export",
        "Crude Bow",
        "--game",
        "2",
        "--data-dir",
        str(fixture),
        "--offline",
        "--quiet",
        "--images-dir",
        str(images),
    )
    assert result.returncode == 1
    assert "BaseItemTypes.dat64" in result.stderr
    assert "already exists" not in result.stderr


@pytest.mark.shared_cli
def test_blocked_images_parent_does_not_mask_missing_export_data(
    tmp_path: Path, exporter_cli: Callable[..., CliResult]
) -> None:
    blocker = tmp_path / "blocker"
    write_text(blocker, "not a folder", encoding="utf-8")
    images = blocker / "images"
    fixture = Path(__file__).resolve().parents[2] / "tests/fixtures/minimal_data"
    result = exporter_cli(
        "item",
        "export",
        "Crude Bow",
        "--game",
        "2",
        "--data-dir",
        str(fixture),
        "--offline",
        "--quiet",
        "--images-dir",
        str(images),
    )
    assert result.returncode == 1
    assert "BaseItemTypes.dat64" in result.stderr
    assert "A parent is not a folder" not in result.stderr
    assert blocker.read_text(encoding="utf-8") == "not a folder"
    assert not images.exists()


@pytest.mark.shared_native("contract.build_verify")
@pytest.mark.usefixtures("check_native_calls")
def test_build_verification_freezes_the_callers_parent_and_filters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "Fábio's cache"
    tables = ("Data/Balance/ItemClasses.datc64", "--force", "--latest")
    request = build_verify(game=1, patch="3.30.0.9", cache_dir=root.name, tables=tables)
    monkeypatch.chdir(tmp_path.parent)
    assert request == BuildVerification(1, "3.30.0.9", root, tables)
    assert request.cache_dir == root
    assert not root.exists()
    assert request.argv == (
        "build",
        "verify",
        "--offline",
        "--game",
        "1",
        "--patch",
        "3.30.0.9",
        "--cache-dir",
        str(root),
        "--table",
        tables[0],
        "--table=--force",
        "--table=--latest",
    )
    args = _parser().parse_args(request.argv)
    assert cast("object", args.check)
    assert cast("object", args.offline)
    assert not cast("object", args.latest)
    assert not cast("object", args.force)
    assert cast("object", args.game) == 1
    assert cast("object", args.table) == list(tables)
    assert cast("object", args.cache) == root
    assert build_verify(game=1, patch="3.30.0.9", cache_dir=root).argv == request.argv[:9]


@pytest.mark.parametrize(
    ("game", "patch", "cache_dir", "tables", "message"),
    [
        (True, "1.2", ".", (), "game"),
        (3, "1.2", ".", (), "game"),
        (2, None, ".", (), "exact patch"),
        (2, "latest", ".", (), "patch"),
        (2, "1.2/../3.4", ".", (), "patch"),
        (2, "1.2", "", (), "cache"),
        (2, "1.2", "  ", (), "cache"),
        (2, "1.2", "https://example.invalid", (), "cache"),
        (2, "1.2", "cache\nparent", (), "cache"),
        (2, "1.2", ".", "ItemClasses", "table"),
        (2, "1.2", ".", ["ItemClasses"], "table"),
        (2, "1.2", ".", ("Stats", ""), "table"),
        (2, "1.2", ".", ("  ",), "table"),
        (2, "1.2", ".", ("a\0b",), "table"),
    ],
)
@pytest.mark.shared_native("contract.build_verify")
@pytest.mark.usefixtures("check_native_calls")
def test_build_verification_never_defaults_missing_or_invalid_fields(
    game: int, patch: str, cache_dir: str, tables: tuple[str, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        pytest.fail(str(build_verify(game=game, patch=patch, cache_dir=cache_dir, tables=tables)))


@pytest.mark.shared_native
def test_unresolvable_cache_parent_is_a_form_error(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_home(_: str) -> str:
        raise RuntimeError("could not find home directory")

    monkeypatch.setattr(Path, "expanduser", no_home)
    with pytest.raises(ValueError, match="absolute path"):
        pytest.fail(str(build_verify(game=2, patch="1.2", cache_dir="~/cache")))
    if native is not None:
        assert "absolute path" in native.reject("contract.cache", "~/cache", None)


@pytest.mark.parametrize("char", ["\r", "\n", "\x1b", "\u202e", "\u200b", "\u2009"])
@pytest.mark.shared_native("contract.gem_find", "contract.item_find")
@pytest.mark.usefixtures("check_native_calls")
def test_local_literals_still_reject_controls_and_other_hidden_spaces(char: str) -> None:
    with pytest.raises(ValueError, match="control"):
        pytest.fail(str(gem_find(f"Gemme\u00a0{char}brute", data_dir=".", language="French")))
    with pytest.raises(ValueError, match="control"):
        pytest.fail(str(item_find("", data_dir=f"Jeu\u202f{char}local", language="French")))


@pytest.mark.shared_native(
    "contract.is_local_label", "contract.is_local_literal", "contract.item_find"
)
@pytest.mark.usefixtures("check_native_calls")
def test_only_selectable_labels_need_a_base_character(tmp_path: Path) -> None:
    mark = "\u034f"
    root = tmp_path / f"Jeu{mark}"
    assert is_local_literal(mark)
    assert not is_local_label(mark)
    assert is_local_label(f"É{mark}")
    assert is_local_label("E\u0301")
    query = item_find(mark, data_dir=root, language="French")
    assert query.data_dir == root
    assert query.argv[-1] == mark


@pytest.mark.shared_native("contract.gem_find", "contract.gem_inspect", "contract.item_find")
@pytest.mark.usefixtures("check_native_calls")
def test_local_reads_pin_the_callers_root_and_keep_dash_prefixed_operands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "Fábio's #data"
    lookup = gem_find("--help", data_dir=root.name, language=" frEnCh ", patch="1.0.0.2.8")
    monkeypatch.chdir(tmp_path.parent)
    assert lookup.data_dir == root
    assert not root.exists()
    assert lookup.language == "French"
    assert lookup.patch == "1.0.0.2.8"
    assert lookup.argv == (
        "gem",
        "find",
        "--offline",
        "--data-dir",
        str(root),
        "--language",
        "French",
        "--patch",
        "1.0.0.2.8",
        "--",
        "--help",
    )
    args = _parser().parse_args(lookup.argv)
    assert cast("object", args.query) == "--help"
    assert cast("object", args.offline)
    assert "--config" not in lookup.argv
    assert item_find("", data_dir=root, language="English").argv == (
        "item",
        "find",
        "--offline",
        "--data-dir",
        str(root),
        "--language",
        "English",
    )
    inspect = gem_inspect("--output", data_dir=root, language="English")
    assert inspect.argv[-2:] == ("--", "--output")
    assert cast("object", _parser().parse_args(inspect.argv).output) is None


@pytest.mark.parametrize(
    ("data_dir", "language", "patch", "query", "message"),
    [
        ("", "English", None, "", "directory"),
        ("  ", "English", None, "", "directory"),
        ("https://example.invalid", "English", None, "", "directory"),
        ("dir\npath", "English", None, "", "control"),
        (".", "", None, "", "language"),
        (".", "french/..", None, "", "language"),
        (".", "English", "latest", "", "patch"),
        (".", "English", None, "A\x00B", "control"),
    ],
)
@pytest.mark.shared_native("contract.item_find")
@pytest.mark.usefixtures("check_native_calls")
def test_invalid_local_reads_never_choose_defaults(
    data_dir: str, language: str, patch: str | None, query: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        pytest.fail(str(item_find(query, data_dir=data_dir, language=language, patch=patch)))


@pytest.mark.parametrize(
    ("name", "gem_id"),
    [
        (None, None),
        (" ", None),
        ("Metadata/Gem", None),
        ("Spark", "Metadata/Gem"),
        (None, "bad"),
        (None, "Metadata/"),
    ],
)
@pytest.mark.shared_native("contract.gem_export", "contract.gem_inspect", "contract.item_export")
@pytest.mark.usefixtures("check_native_calls")
def test_local_drafts_and_inspection_require_one_typed_selector(
    name: str | None, gem_id: str | None
) -> None:
    with pytest.raises(ValueError, match="--id"):
        pytest.fail(str(gem_inspect(name, gem_id=gem_id, data_dir=".", language="English")))
    with pytest.raises(ValueError, match="--id"):
        pytest.fail(str(gem_export(name, gem_id=gem_id, data_dir=".", language="English")))
    with pytest.raises(ValueError, match="--id"):
        pytest.fail(str(item_export(name, item_id=gem_id, data_dir=".", language="English")))


@pytest.mark.shared_native("contract.gem_export", "contract.item_export")
@pytest.mark.usefixtures("check_native_calls")
def test_local_drafts_keep_option_like_names_and_filters_literal(tmp_path: Path) -> None:
    item = item_export("--all", data_dir=tmp_path, language="French")
    assert item.argv[:3] == ("item", "export", "--offline")
    args = _parser().parse_args(item.argv)
    assert cast("object", args.name) == ["--all"]
    assert not cast("object", args.all)
    assert cast("object", args.game) == _POE2_GAME
    assert cast("object", args.format) == "wikitext"
    assert cast("object", args.language) == "French"
    assert cast("object", args.output) is None
    assert cast("object", args.output_dir) is None
    assert cast("object", args.images) is None

    gem = gem_export("--output", effect="--allow-download", data_dir=tmp_path, language="English")
    assert gem.argv[:3] == ("gem", "export", "--offline")
    args = _parser().parse_args(gem.argv)
    assert cast("object", args.gem) == "--output"
    assert cast("object", args.effect) == "--allow-download"
    assert cast("object", args.output) is None
    assert cast("object", args.output_dir) is None
    assert not cast("object", args.allow_download)


@pytest.mark.parametrize("effect", ["", "  ", "Effect\nID"])
@pytest.mark.shared_native("contract.gem_export")
@pytest.mark.usefixtures("check_native_calls")
def test_invalid_effect_cannot_expand_a_gem_draft(effect: str) -> None:
    with pytest.raises(ValueError, match="granted-effect"):
        pytest.fail(str(gem_export("Spark", effect=effect, data_dir=".", language="English")))


@pytest.mark.shared_native("contract.table_export", "contract.table_find")
@pytest.mark.usefixtures("check_native_calls")
def test_table_requests_keep_names_and_sources_literal() -> None:
    assert table_find("-foo", game=1).argv == ("table", "find", "--game", "1", "--", "-foo")
    assert table_find("", game=2, patch="1.0.0.2.8").argv == (
        "table",
        "find",
        "--game",
        "2",
        "--patch",
        "1.0.0.2.8",
    )
    assert table_export(
        "--all",
        game=1,
        data_dir=Path("-game data"),
        language="English",
        compact=True,
        objects=True,
        output=Path("-a.json"),
    ).argv == (
        "table",
        "export",
        "--game",
        "1",
        "--format",
        "json",
        "--data-dir=-game data",
        "--language",
        "English",
        "--compact",
        "--objects",
        "--output=-a.json",
        "--",
        "--all",
    )
    with pytest.raises(ValueError, match="game"):
        pytest.fail(str(table_find("", game=3)))
    with pytest.raises(ValueError, match="patch"):
        pytest.fail(str(table_find("", game=1, patch="1.2")))
    with pytest.raises(ValueError, match="table"):
        pytest.fail(str(table_export(" ", game=1, data_dir=Path(), language="English")))
    with pytest.raises(ValueError, match="An explicit layout requires PoE 2"):
        pytest.fail(
            str(table_export("Stats", game=1, data_dir=Path(), language="English", patch="1.2"))
        )


@pytest.mark.parametrize(
    ("topic", "series_id", "modules"),
    [
        ("atlas", "Map2", ()),
        ("module", None, ("delve", "heist")),
        ("mastery", None, ()),
    ],
)
@pytest.mark.shared_native("contract.release_preview", "contract.release_publish")
@pytest.mark.usefixtures("check_native_calls")
def test_poe1_preview_and_publish_share_the_site_directory(
    tmp_path: Path, topic: str, series_id: str | None, modules: tuple[str, ...]
) -> None:
    if topic == "atlas":
        job = release_preview(
            topic,
            patch="3.30.0.9.2",
            game=1,
            data_dir=tmp_path,
            state_dir=tmp_path,
            live=True,
            series_id=series_id,
        )
    elif topic == "module":
        job = release_preview(
            topic,
            patch="3.30.0.9.2",
            game=1,
            data_dir=tmp_path,
            state_dir=tmp_path,
            live=True,
            modules=modules,
        )
    else:
        job = release_preview(
            topic, patch="3.30.0.9.2", game=1, data_dir=tmp_path, state_dir=tmp_path, live=True
        )
    assert job.argv[:3] == ("wiki", "compare", "--live")
    args = _parser().parse_args(job.argv)
    assert cast("object", args.topic) == [topic]
    assert cast("object", args.game) == 1
    assert cast("object", args.series_id) == series_id
    assert tuple(cast("list[str] | None", args.module) or ()) == modules
    assert job.directory == tmp_path / "poewiki.net" / job.patch / cast("str", args.run_id)
    publication = release_publish(
        job, approval=job.directory / "approve", digest="0" * 64, limit=1, create=False
    )
    assert publication.game == 1
    assert publication.directory.parent == job.directory.parent
    assert "--game" not in publication.argv


@pytest.mark.shared_native
def test_preview_dispatch_preserves_the_validated_comparison(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from pypoe.game.source.builds import PatchVersion
    from pypoe.wiki import workflow
    from pypoe.wiki.release import Comparison

    received: list[object] = []
    monkeypatch.setattr(workflow, "compare", received.append)
    preview = release_preview(
        "item",
        patch="1.2",
        data_dir=tmp_path,
        state_dir=tmp_path,
        live=True,
        login_reader=True,
        discovery="smart",
        allow_download=True,
        seed_dump=tmp_path / "seed",
        cache_file=tmp_path / "cache",
        titles=("--create", "Crude Bow"),
        fields=("name", "--field"),
        reviewed=tmp_path / "selection",
        reviewed_sha256="a" * 64,
    )
    assert main_cli(preview.argv) == 0
    assert received == [
        Comparison(
            topics=("item",),
            patch=PatchVersion("1.2"),
            data_dir=str(tmp_path),
            output=tmp_path,
            run_id=preview.directory.name,
            cache=tmp_path / "cache",
            login_reader=True,
            discovery="smart",
            allow_download=True,
            check_existing=True,
            seed_dump=tmp_path / "seed",
            titles=("--create", "Crude Bow"),
            fields=("name", "--field"),
            marks=tmp_path / "selection",
            marks_digest="a" * 64,
        )
    ]
    if native is not None:
        assert native("contract.dispatch", preview.argv) == received
