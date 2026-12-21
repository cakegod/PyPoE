"""Help is a read-only way to explore even commands that publish edits."""

import argparse
import asyncio
import os
import shlex
import sys
import textwrap
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, NoReturn, cast
from unittest.mock import Mock

import pytest

from pypoe.cli.frontend import main_cli
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.support.settings import default_path
from tests.conftest import write_bytes, write_text
lazy from pypoe.cli.arguments import CommandParser

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

REPO = Path(__file__).resolve().parents[2]
_USAGE_ERROR = 2
_TIMEOUT_SECONDS = 15


class _ProcessResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


def _parser() -> CommandParser:
    from pypoe.cli.commands import command_tree
    from pypoe.cli.commands.terminal import launch
    from pypoe.cli.guide import start

    def guide(args: argparse.Namespace) -> int:
        return start(args, main_cli)

    return command_tree(launch=launch, guide=guide)


def _subparsers_action_type() -> object:
    values = cast("Mapping[str, object]", vars(argparse))
    return values["_SubParsersAction"]


def _guide_commands() -> list[object]:
    cases: list[object] = []
    for guide in sorted((REPO / "docs" / "guides").glob("*.md")):
        lines = enumerate(guide.read_text(encoding="utf-8").splitlines(), start=1)
        for number, raw_line in lines:
            if raw_line.startswith("pypoe "):
                line = raw_line
                while line.endswith("\\"):
                    line = line[:-1] + next(lines)[1]
                cases.append(pytest.param(line, id=f"{guide.name}:{number}"))
    assert bool(cases), "No pypoe examples found in docs/guides"
    return cases


@pytest.mark.parametrize("line", _guide_commands())
def test_guide_commands_parse_without_enabling_publication(line: str) -> None:
    command = [DEFAULT_BUILD.value if word == "BUILD" else word for word in shlex.split(line)]
    args = _parser().parse_args(command[1:])
    assert callable(cast("object", args.func)), line
    assert getattr(args, "plan", None) is None, line
    assert not getattr(args, "publish", False), line


def _command_id(path: tuple[str, ...]) -> str:
    return "-".join(path) or "root"


@pytest.mark.parametrize(
    "path", [(), ("config",), ("wiki", "publish"), ("table", "export")], ids=_command_id
)
@pytest.mark.parametrize("profile", [None, b"[Config\nbroken"], ids=["absent", "corrupt"])
def test_help_paths_match_flags_without_loading_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    path: tuple[str, ...],
    profile: bytes | None,
) -> None:
    for variable in ("HOME", "APPDATA", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path))
    config = default_path()
    if profile is not None:
        config.parent.mkdir()
        write_bytes(config, profile)

    assert main_cli(["help", *path]) == 0
    help_output = capsys.readouterr()
    assert help_output.out.startswith(f"Usage: {' '.join(('pypoe', *path))}")
    assert not bool(help_output.err)
    with pytest.raises(SystemExit) as exit_info:
        pytest.fail(str(main_cli([*path, "--help"])))
    assert exit_info.value.code == 0
    assert capsys.readouterr() == help_output
    if profile is None:
        assert not bool(list(tmp_path.iterdir()))
    else:
        assert config.read_bytes() == profile
        assert list(config.parent.iterdir()) == [config]


@pytest.mark.parametrize("extra", ["edits.json", "--publish", "--"])
def test_help_cannot_execute_an_action(extra: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        pytest.fail(str(main_cli(["help", "wiki", "publish", extra])))
    assert exit_info.value.code == _USAGE_ERROR
    assert "pypoe wiki publish --help" in capsys.readouterr().err


def test_usage_includes_required_flags_and_names(capsys: pytest.CaptureFixture[str]) -> None:
    assert main_cli(["help", "schema", "generate"]) == 0
    usage = capsys.readouterr().out.splitlines()[0]
    assert "(--upstream | SOURCE)" in usage
    assert "-o FILE" not in usage
    assert main_cli(["help", "wiki", "compare"]) == 0
    usage = capsys.readouterr().out.splitlines()[0]
    assert "--wiki-snapshot FILE" in usage
    assert "--live" in usage
    assert main_cli(["help", "wiki", "publish"]) == 0
    usage = capsys.readouterr().out.splitlines()[0]
    assert "APPROVAL" in usage
    assert "--sha256 HASH" in usage


@pytest.mark.parametrize(
    "path",
    [
        (),
        ("tui",),
        ("tui", "table"),
        ("build",),
        ("build", "download"),
        ("gem",),
        ("wiki",),
        ("wiki", "compare"),
    ],
    ids=_command_id,
)
def test_narrow_help_keeps_commands_copyable_and_defaults_in_sync(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], path: tuple[str, ...]
) -> None:
    monkeypatch.setenv("COLUMNS", "50")
    assert main_cli(["help", *path]) == 0
    output = capsys.readouterr()
    assert not bool(output.err)
    examples = [line.strip() for line in output.out.splitlines() if line.startswith("  pypoe ")]
    assert bool(examples)
    parser = _parser()
    for line in examples:
        args = parser.parse_args(shlex.split(line)[1:])
        assert callable(cast("object", args.func)), line
        assert not getattr(args, "publish", False), line
        if line.startswith("pypoe build download --patch"):
            assert cast("object", args.patch) == DEFAULT_BUILD, line


def test_discovery_does_not_import_game_or_wiki_backends(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home), USERPROFILE=str(home))
    env.update(PYTHONPATH=str(REPO), PYTHONIOENCODING="utf-8")
    # Start clean; other tests have already imported these backends.
    script = textwrap.dedent("""\
        import sys
        from pypoe.cli.frontend import main_cli

        forbidden = (
            "numpy",
            "pyarrow",
            "requests",
            "textual",
            "pypoe.tui",
            "pypoe.game.storage.bundle",
            "pypoe.wiki.poe2.publishing",
        )
        commands = (
            [],
            ["help", "table", "export"],
            ["help", "tui"],
            ["help", "tui", "table"],
            ["gem"],
            ["wiki"],
            ["config", "get", "language"],
        )
        for command in commands:
            assert main_cli(command) == 0, command
            loaded = {
                name for name in sys.modules
                if any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden)
            }
            assert not loaded, (command, sorted(loaded))
        """)

    async def run_check() -> _ProcessResult:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            script,
            cwd=str(tmp_path),
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=_TIMEOUT_SECONDS)
        assert process.returncode is not None
        return _ProcessResult(process.returncode, stdout.decode("utf-8"), stderr.decode("utf-8"))

    result = asyncio.run(run_check())
    assert result.returncode == 0, result.stdout + result.stderr
    assert not bool(result.stderr)
    assert not bool(list(home.iterdir()))


@pytest.mark.parametrize(
    ("words", "hint"),
    [
        (["--confing", "file", "config"], "--config"),
        (["gem", "inspect"], 'pypoe gem inspect "Ice Nova"'),
        (["item", "export", "--filter-name", "["], "invalid regular expression"),
        (["item", "export", "--filter-id", ""], "give a pattern"),
        (["wiki", "publish"], "pypoe wiki publish --help"),
    ],
)
def test_input_errors_offer_a_local_fix(
    words: list[str], hint: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        pytest.fail(str(main_cli(words)))
    assert exit_info.value.code == _USAGE_ERROR
    output = capsys.readouterr()
    assert hint in output.err
    assert not bool(output.out)


@pytest.mark.parametrize(
    "prefix",
    [
        (),
        ("--debug",),
        ("--config", "my.conf", "unique"),
        ("unique", "--quiet"),
        ("unique", "export", "Widowhail"),
        ("config", "get"),
        ("help",),
        ("help", "unique"),
        ("help", "unique", "export"),
    ],
)
@pytest.mark.parametrize("args", [["--wiki-password", "private"], ["--wiki-password=private"]])
def test_unknown_flag_values_are_not_repeated(
    prefix: tuple[str, ...], args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli([*prefix, *args])))
    assert exc.value.code == _USAGE_ERROR
    output = capsys.readouterr()
    assert not bool(output.out)
    assert "--wiki-password" in output.err
    assert "private" not in output.err


@pytest.mark.parametrize(
    "words",
    [
        ["--config", "a", "config", "get", "language", "--config=b"],
        ["--quiet", "unique", "-q", "find", "hail"],
        ["unique", "export", "-oone", "--output=two", "Widowhail"],
        ["wiki", "publish", "--limit", "1", "--limit=50"],
        ["wiki", "compare", "--live", "--state-dir", "a", "--state-dir", "b"],
    ],
)
def test_duplicate_options_stop_before_dispatch(
    words: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unexpected(*args: object) -> NoReturn:
        del args
        pytest.fail("A duplicate option reached command dispatch")

    monkeypatch.setattr("pypoe.cli.frontend.run", unexpected)
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli(words)))
    assert exc.value.code == _USAGE_ERROR
    output = capsys.readouterr()
    assert not bool(output.out)
    assert "only be supplied once" in output.err


def test_argparse_compatibility_guard_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    from pypoe.cli.arguments import CommandParser

    monkeypatch.delattr(_subparsers_action_type(), "_get_subactions")
    with pytest.raises(RuntimeError, match=r"CPython 3\.15"):
        pytest.fail(str(CommandParser()))


def test_repeated_selectors_still_accumulate_and_parser_state_resets() -> None:
    parser = _parser()
    for _ in range(2):
        args = parser.parse_args(["-q", "item", "export", "--id", "A", "--id=B"])
        assert bool(cast("object", args.quiet))
        assert cast("object", args.id) == ["A", "B"]


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish", "powershell"])
def test_completion_covers_lazy_commands_without_reading_config(
    shell: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "bad.conf"
    write_text(config, "[Config", encoding="utf-8")
    with pytest.raises(SystemExit) as result:
        pytest.fail(str(main_cli(["--config", str(config), "--completion", shell])))
    assert result.value.code == 0
    script = capsys.readouterr()
    assert not bool(script.err)
    for word in (
        "pypoe",
        "ascendancy",
        "tui",
        "unique",
        "parquet",
        "package",
        "verify",
        "--wiki-snapshot",
        "poe2_data_dir",
        "--patch",
    ):
        assert word in script.out
    assert str(config) not in script.out


@pytest.mark.parametrize("command", ["export", "inspect"])
def test_gem_names_are_one_operand(command: str) -> None:
    parser = _parser()
    assert cast("object", parser.parse_args(["gem", command, "Ice Nova"]).gem) == "Ice Nova"
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli(["gem", command, "Ice", "Nova"])))
    assert exc.value.code == _USAGE_ERROR


def test_gem_text_and_art_are_separate_destinations(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(
            str(main_cli(["gem", "export", "Ice Nova", "--text", "ice.wiki", "-o", "package"]))
        )
    assert exc.value.code == _USAGE_ERROR
    assert "--text" in capsys.readouterr().err


@pytest.mark.parametrize("prefix", [(), ("gem",), ("help", "gem"), ("module", "export")])
@pytest.mark.parametrize("option", [("-w", "private"), ("-wprivate",), ("-w=private",)])
def test_unknown_short_flags_do_not_disclose_their_values(
    prefix: tuple[str, ...], option: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli([*prefix, *option])))
    assert exc.value.code == _USAGE_ERROR
    output = capsys.readouterr()
    assert not bool(output.out)
    assert "-w" in output.err
    assert "private" not in output.err


@pytest.mark.parametrize("prefix", [(), ("unique",), ("unique", "export", "Widowhail")])
@pytest.mark.parametrize("option", [("-qw", "private"), ("-qwprivate",), ("-qw=private",)])
def test_unknown_short_flag_in_cluster_cannot_disclose_value(
    prefix: tuple[str, ...], option: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli([*prefix, *option])))
    output = capsys.readouterr()
    assert exc.value.code == _USAGE_ERROR
    assert not bool(output.out)
    assert "-w" in output.err
    assert "private" not in output.err


def test_clusters_stop_at_a_value_or_literal_operand() -> None:
    args = _parser().parse_args(["unique", "export", "-qodraft.wiki", "--", "-qwLITERAL"])
    assert bool(cast("object", args.quiet))
    assert cast("object", args.output) == Path("draft.wiki")
    assert cast("object", args.name) == ["-qwLITERAL"]


@pytest.mark.parametrize("blank", ["", " \t"])
@pytest.mark.parametrize(
    ("words", "option"),
    [
        (["build", "download", "--latest"], "--cache-dir"),
        (["wiki", "compare", "--live"], "--draft"),
        (["wiki", "compare"], "--wiki-snapshot"),
        (["wiki", "audit", "--live"], "--cache-file"),
        (["unique", "export", "Widowhail"], "--output"),
        (["start"], "--data-dir"),
        (["site", "export", "--live"], "--output-dir"),
        (
            ["wiki", "compare", "--live"],
            "--data-dir",
        ),
        (
            ["wiki", "compare", "--live"],
            "--state-dir",
        ),
    ],
)
def test_blank_path_rejected_before_any_effect(
    words: list[str],
    option: str,
    blank: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    effect = Mock(side_effect=AssertionError("unexpected side effect"))
    for name in (
        "pypoe.wiki.workflow.ReleaseLog",
        "pypoe.wiki.api.WikiAPI",
        "pypoe.game.source.fetch.latest_build",
        "pypoe.game.source.fetch.fetch",
    ):
        monkeypatch.setattr(name, effect)
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli([*words, option, blank])))
    effect.assert_not_called()
    output = capsys.readouterr()
    assert exc.value.code == _USAGE_ERROR
    assert not bool(output.out)
    assert option in output.err
    assert "non-blank" in output.err


def test_explicit_current_directory_and_empty_search_are_valid() -> None:
    parser = _parser()
    search = parser.parse_args(["item", "find", "", "--data-dir", "."])
    assert not bool(cast("object", search.query))
    assert cast("object", search.data_dir) == "."
    assert (
        cast("object", parser.parse_args(["build", "verify", "--cache-dir", "."]).cache) == Path()
    )
    preview = parser.parse_args(["wiki", "compare", "--live", "--state-dir", "."])
    assert cast("object", preview.output) == Path()


@pytest.mark.parametrize(
    "args",
    [
        ["build", "download"],
        ["build", "download", "--latest"],
        ["wiki", "compare", "--live", "--page", "Crude Bow"],
        ["wiki", "publish", "approved.json", "--sha256", "f" * 64],
        ["wiki", "compare", "--topic", "artwork", "--live", "--page", "Ice Nova"],
        ["wiki", "verify", "run"],
        ["wiki", "login"],
        ["wiki", "audit", "--live"],
        ["site", "export", "--live"],
        ["wiki", "compare", "--live"],
        ["schema", "generate", "--upstream", "-o", "schema.py"],
        ["schema", "generate", "https://example.invalid/schema", "-o", "schema.py"],
        ["gem", "package", "--allow-download", "--output-dir", "art", "Ice Nova"],
    ],
)
def test_offline_rejects_all_network_modes_before_dispatch(
    args: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unexpected(*_: object) -> NoReturn:
        pytest.fail("unexpected dispatch")

    monkeypatch.setattr("pypoe.cli.frontend.run", unexpected)
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli([*args, "--offline"])))
    output = capsys.readouterr()
    assert exc.value.code == _USAGE_ERROR
    assert "--offline" in output.err
    assert not bool(output.out)


@pytest.mark.parametrize(
    "args",
    [
        ["wiki", "compare", "--page", "Crude Bow"],
        ["wiki", "audit"],
        ["wiki", "compare"],
        ["wiki", "publish", "approval.json"],
        ["wiki", "publish", "--sha256", "f" * 64],
        ["wiki", "publish", "approval", "--sha256", "f" * 64, "--limit", "0"],
        ["wiki", "publish", "approval", "--sha256", "f" * 64, "--batch-size", "51"],
        ["wiki", "publish", "approval", "--sha256", "f" * 64, "--create"],
        ["wiki", "compare", "--live", "--topic", "gem", "--all"],
        ["wiki", "compare", "--wiki-snapshot", "saved.jsonl", "--live"],
        ["schema", "generate", "-o", "schema.py"],
        ["build", "verify", "--latest"],
        ["build", "verify", "--force"],
        ["build", "download", "--latest", "--patch", "1.0"],
        ["gem", "package", "Ice Nova"],
        ["gem", "export", "--allow-download", "Ice Nova"],
        ["gem", "export", "Metadata/Items/Test"],
        ["gem", "export", "--id", "Ice Nova"],
        ["gem", "inspect", "--id", "Metadata/Items/Test", "Ice Nova"],
    ],
)
def test_missing_or_conflicting_intent_cannot_dispatch(
    args: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unexpected(*_: object) -> NoReturn:
        pytest.fail("unexpected dispatch")

    monkeypatch.setattr("pypoe.cli.frontend.run", unexpected)
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli(args)))
    output = capsys.readouterr()
    assert exc.value.code == _USAGE_ERROR
    assert bool(output.err)
    assert not bool(output.out)


def test_command_index_is_complete_and_matches_the_cli() -> None:
    parser = _parser()

    def commands(node: CommandParser) -> Iterator[CommandParser]:
        children = node.children
        if callable(cast("object", node.get_default("func"))):
            yield node
        for child in children.values():
            yield from commands(child)

    index = dict(parser.command_index())
    assert set(index) == set(commands(parser))
    for task, summary in index.items():
        assert bool(task.description)
        assert bool(summary)
        assert task.format_help().startswith(f"Usage: {task.prog}")


@pytest.mark.parametrize("route", [["gem", "export"], ["table", "find"], ["start", "item"]])
def test_unquoted_search_or_name_explains_how_to_fix_it(
    capsys: pytest.CaptureFixture[str], route: list[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        pytest.fail(str(main_cli([*route, "Ice", "Nova"])))
    assert exc.value.code == _USAGE_ERROR
    assert "Quote a name or search phrase" in capsys.readouterr().err


@pytest.mark.parametrize("quiet", [True, False])
def test_no_matches_hint_is_only_for_an_interactive_terminal(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    quiet: bool,
) -> None:
    for stream in (sys.stderr, sys.stdout):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    args = ["unique", "find", "widwhail"]
    if quiet:
        args.append("--quiet")
    assert main_cli(args) == 0
    captured = capsys.readouterr()
    assert not bool(captured.out)
    assert ("Did you mean Widowhail?" in captured.err) is not quiet
