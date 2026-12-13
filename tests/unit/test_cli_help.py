"""Help is a read-only way to explore even commands that publish edits."""

import os
import shlex
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from PyPoE.cli.frontend import _parser, main_cli
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.support.settings import default_path

REPO = Path(__file__).resolve().parents[2]


def _guide_commands():
    cases = []
    for guide in sorted((REPO / "docs" / "guides").glob("*.md")):
        for number, line in enumerate(guide.read_text(encoding="utf-8").splitlines(), start=1):
            if line.startswith("pypoe "):
                cases.append(pytest.param(line, id=f"{guide.name}:{number}"))
    assert cases, "No pypoe examples found in docs/guides"
    return cases


@pytest.mark.parametrize("line", _guide_commands())
def test_guide_commands_parse_without_enabling_publication(line):
    command = [DEFAULT_BUILD.value if word == "BUILD" else word for word in shlex.split(line)]
    args = _parser().parse_args(command[1:])
    assert callable(args.func), line
    assert getattr(args, "plan", None) is None, line
    assert not getattr(args, "publish", False), line


def _command_id(path):
    return "-".join(path) or "root"


@pytest.mark.parametrize(
    "path", [(), ("settings",), ("update", "publish"), ("export", "table")], ids=_command_id
)
@pytest.mark.parametrize("profile", [None, b"[Config\nbroken"], ids=["absent", "corrupt"])
def test_help_paths_match_flags_without_loading_settings(
    tmp_path, monkeypatch, capsys, path, profile
):
    for variable in ("HOME", "APPDATA", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path))
    config = default_path()
    if profile is not None:
        config.parent.mkdir()
        config.write_bytes(profile)

    assert main_cli(["help", *path]) == 0
    help_output = capsys.readouterr()
    assert help_output.out.startswith(f"Usage: {' '.join(('pypoe', *path))}")
    assert not help_output.err
    with pytest.raises(SystemExit) as exit_info:
        main_cli([*path, "--help"])
    assert exit_info.value.code == 0
    assert capsys.readouterr() == help_output
    if profile is None:
        assert not list(tmp_path.iterdir())
    else:
        assert config.read_bytes() == profile
        assert list(config.parent.iterdir()) == [config]


@pytest.mark.parametrize("extra", ["edits.json", "--publish", "--"])
def test_help_cannot_execute_an_action(extra, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main_cli(["help", "update", "publish", extra])
    assert exit_info.value.code == 2
    assert "pypoe update publish --help" in capsys.readouterr().err


def test_usage_includes_required_flags_and_names(capsys):
    main_cli(["help", "data", "schema"])
    usage = capsys.readouterr().out.splitlines()[0]
    assert "[SOURCE]" in usage and "-o FILE" in usage
    main_cli(["help", "update", "preview"])
    usage = capsys.readouterr().out.splitlines()[0]
    assert "PAGE [PAGE ...]" in usage


@pytest.mark.parametrize(
    "path",
    [(), ("data",), ("data", "download"), ("gem",), ("update",), ("update", "run")],
    ids=_command_id,
)
def test_narrow_help_keeps_commands_copyable_and_defaults_in_sync(monkeypatch, capsys, path):
    monkeypatch.setenv("COLUMNS", "50")
    assert main_cli(["help", *path]) == 0
    output = capsys.readouterr()
    assert not output.err
    examples = [line.strip() for line in output.out.splitlines() if line.startswith("  pypoe ")]
    assert examples
    parser = _parser()
    for line in examples:
        args = parser.parse_args(shlex.split(line)[1:])
        assert callable(args.func), line
        assert not getattr(args, "publish", False), line
        if line.startswith("pypoe data download"):
            assert args.patch == DEFAULT_BUILD, line


def test_discovery_does_not_import_game_or_wiki_backends(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home), USERPROFILE=str(home))
    env.update(PYTHONPATH=str(REPO), PYTHONIOENCODING="utf-8")
    # Start clean; other tests have already imported these backends.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            textwrap.dedent("""\
                import sys
                from PyPoE.cli.frontend import main_cli

                forbidden = (
                    "numpy",
                    "pyarrow",
                    "requests",
                    "PyPoE.game.storage.bundle",
                    "PyPoE.wiki.poe2.publishing",
                )
                commands = (
                    [],
                    ["help", "export", "table"],
                    ["gem"],
                    ["update"],
                    ["settings", "get", "language"],
                )
                for command in commands:
                    assert main_cli(command) == 0, command
                    loaded = {
                        name for name in sys.modules
                        if any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden)
                    }
                    assert not loaded, (command, sorted(loaded))
                """),
        ],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not result.stderr
    assert not list(home.iterdir())


@pytest.mark.parametrize(
    ("words", "hint"),
    [
        (["--confing", "file", "settings"], "--config"),
        (["gem", "inspect"], 'pypoe gem inspect "Ice Nova"'),
        (["export", "item", "--filter-name", "["], "invalid regular expression"),
        (["export", "item", "--filter-id", ""], "give a pattern"),
        (["update", "publish"], "pypoe update publish --help"),
    ],
)
def test_input_errors_offer_a_local_fix(words, hint, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main_cli(words)
    assert exit_info.value.code == 2
    output = capsys.readouterr()
    assert hint in output.err
    assert not output.out


@pytest.mark.parametrize(
    "prefix",
    [
        (),
        ("--debug",),
        ("--config", "my.conf", "export"),
        ("export", "--quiet"),
        ("export", "unique", "Widowhail"),
        ("settings", "get"),
        ("help",),
        ("help", "export"),
        ("help", "export", "unique"),
    ],
)
@pytest.mark.parametrize("args", [["--wiki-password", "private"], ["--wiki-password=private"]])
def test_unknown_flag_values_are_not_repeated(prefix, args, capsys):
    with pytest.raises(SystemExit) as exc:
        main_cli([*prefix, *args])
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "--wiki-password" in output.err and "private" not in output.err


@pytest.mark.parametrize(
    "words",
    [
        ["--config", "a", "settings", "get", "language", "--config=b"],
        ["--quiet", "data", "-q", "uniques", "hail"],
        ["export", "unique", "-oone", "--output=two", "Widowhail"],
        ["update", "run", "--limit", "1", "--limit=50"],
        ["update", "run", "--only", "items", "mods", "--only", "gems"],
    ],
)
def test_duplicate_options_stop_before_dispatch(words, monkeypatch, capsys):
    def unexpected(*args):
        pytest.fail("A duplicate option reached command dispatch")

    monkeypatch.setattr("PyPoE.cli.frontend.run", unexpected)
    with pytest.raises(SystemExit) as exc:
        main_cli(words)
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out and "only be supplied once" in output.err


def test_repeated_selectors_still_accumulate_and_parser_state_resets():
    parser = _parser()
    for _ in range(2):
        args = parser.parse_args(["-q", "export", "item", "--id", "A", "--id=B"])
        assert args.quiet and args.id == ["A", "B"]


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish", "powershell"])
def test_completion_covers_lazy_commands_without_reading_config(shell, tmp_path, capsys):
    config = tmp_path / "bad.conf"
    config.write_text("[Config", encoding="utf-8")
    with pytest.raises(SystemExit) as result:
        main_cli(["--config", str(config), "--completion", shell])
    assert result.value.code == 0
    script = capsys.readouterr()
    assert not script.err
    for word in ("pypoe", "ascendancy", "uniques", "parquet", "poe2_data_dir", "--patch"):
        assert word in script.out
    assert str(config) not in script.out


@pytest.mark.parametrize("command", ["export", "inspect"])
@pytest.mark.parametrize("name", [["Ice Nova"], ["Ice", "Nova"]])
def test_gem_names_accept_ordinary_spaces(command, name):
    args = _parser().parse_args(["gem", command, *name])
    assert args.gem == "Ice Nova"


def test_gem_text_and_art_are_separate_destinations(capsys):
    with pytest.raises(SystemExit) as exc:
        main_cli(["gem", "export", "Ice Nova", "--text", "ice.wiki", "-o", "package"])
    assert exc.value.code == 2
    assert "--text" in capsys.readouterr().err
