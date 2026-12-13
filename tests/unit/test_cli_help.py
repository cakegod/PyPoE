"""Help is a read-only way to explore even commands that publish edits."""

import shlex
from pathlib import Path

import pytest

from PyPoE.cli.frontend import _parser, main_cli
from PyPoE.game.source.builds import DEFAULT_BUILD


def test_guide_commands_parse_with_the_default_build():
    root = Path(__file__).resolve().parents[2]
    parser = _parser()
    for guide in (root / "docs" / "guides").glob("*.md"):
        for line in guide.read_text(encoding="utf-8").splitlines():
            if line.startswith("pypoe "):
                command = line.replace("BUILD", DEFAULT_BUILD.value)
                args = parser.parse_args(shlex.split(command)[1:])
                assert callable(args.func), (guide, line)
                assert not getattr(args, "publish", False), (guide, line)


def test_help_paths_match_flags_without_loading_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    for path in ([], ["settings"], ["update", "publish"], ["export", "table"]):
        assert main_cli(["help", *path]) == 0
        help_text = capsys.readouterr().out
        with pytest.raises(SystemExit) as exit_info:
            main_cli([*path, "--help"])
        assert exit_info.value.code == 0
        assert capsys.readouterr().out == help_text
    assert not list(tmp_path.iterdir())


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


def test_narrow_help_keeps_commands_copyable_and_defaults_in_sync(monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "50")
    parser = _parser()
    for path in ([], ["data"], ["data", "download"], ["gem"], ["update"], ["update", "run"]):
        parser.show_help(path)
        text = capsys.readouterr().out
        examples = [line.strip() for line in text.splitlines() if line.startswith("  pypoe ")]
        assert examples
        for line in examples:
            args = parser.parse_args(shlex.split(line)[1:])
            assert callable(args.func)
            assert not getattr(args, "publish", False)
            if line.startswith("pypoe data download"):
                assert args.patch == DEFAULT_BUILD


def test_discovery_does_not_import_game_or_wiki_backends():
    import subprocess
    import sys

    # Start clean. Other tests may already have loaded the game client.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from PyPoE.cli.frontend import main_cli
for command in ([], ["help", "export", "table"], ["gem"], ["update"], ["settings", "get", "language"]):
    assert main_cli(command) == 0
assert not {"numpy", "pyarrow", "requests", "PyPoE.game.storage.bundle"} & sys.modules.keys()
""",
        ],
        check=True,
    )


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


@pytest.mark.parametrize("args", [["--wiki-password", "private"], ["--wiki-password=private"]])
def test_unknown_flag_values_are_not_repeated(args, capsys):
    with pytest.raises(SystemExit):
        main_cli(["export", "unique", "Widowhail", *args])
    error = capsys.readouterr().err
    assert "--wiki-password" in error and "private" not in error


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
