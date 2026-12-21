"""Exercise the installed distribution outside the source checkout."""

import asyncio
import os
import sys
from contextlib import chdir, redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.metadata import distribution
from importlib.resources import files
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple, TypedDict
from unittest.mock import patch

import msgspec

import pypoe
from pypoe.cli.frontend import main_cli

SITE_ASSETS = {
    "Item.lua",
    "Skill.lua",
    "PyPoE.lua",
    "Game-data.wiki",
    "gem-sections.css",
}


class _Asset(TypedDict):
    path: str
    status: str
    revision: str | None
    sha256: str


class _Manifest(TypedDict):
    assets: list[_Asset]


# This file also runs under python -I on stdin in the installed Docker image.
# No other repository tools are available there.
class _Output(NamedTuple):
    stdout: str
    stderr: str


class _Runner:
    wrapper: Path
    work: Path
    env: dict[str, str]

    def __init__(self, wrapper: Path, work: Path, env: dict[str, str]) -> None:
        self.wrapper = wrapper
        self.work = work
        self.env = env

    def __call__(
        self,
        *args: str,
        stdin: str = "",
        launcher: tuple[str, ...] = (),
        expected_status: int = 0,
    ) -> _Output:
        command = launcher or (str(self.wrapper),)
        return asyncio.run(self._run((*command, *args), stdin, expected_status))

    async def _run(self, command: tuple[str, ...], stdin: str, expected: int) -> _Output:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=self.work,
            env=self.env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(stdin.encode()), 30)
        except TimeoutError:
            process.kill()
            _ = await process.wait()
            raise
        output = _Output(stdout.decode(), stderr.decode())
        assert process.returncode == expected, (command, output)
        return output


def _check_distribution() -> Path:
    dist = distribution("PyPoE")
    assert pypoe.__version__ == dist.version, "Runtime and installed versions differ"
    installed_module = Path(str(dist.locate_file("pypoe/__init__.py"))).resolve()
    assert Path(pypoe.__file__).resolve() == installed_module, (
        "PyPoE did not import from the installed distribution"
    )
    scripts = {entry.name: entry for entry in dist.entry_points if entry.group == "console_scripts"}
    assert set(scripts) == {"pypoe"}
    assert scripts["pypoe"].value == "pypoe.cli.frontend:main_cli"
    wrapper = Path(sys.executable).with_name("pypoe.exe" if os.name == "nt" else "pypoe")
    assert wrapper.is_file(), f"Missing installed console script at {wrapper}"

    resources = files("pypoe")
    for relative in (
        "py.typed",
        "resources/poe2/poe2db_uniques.json",
        "resources/poe2/custom_descriptions.txt",
        *(f"wiki/poe2/site/{name}" for name in sorted(SITE_ASSETS)),
    ):
        path = resources.joinpath(*relative.split("/"))
        assert path.is_file(), f"Missing {relative}"
    return wrapper


def _check_help(runner: _Runner) -> None:
    version = runner("--version")
    assert version.stdout == f"PyPoE {pypoe.__version__}\n"
    assert not bool(version.stderr)
    assert runner("--version", launcher=(sys.executable, "-I", "-m", "PyPoE")) == version
    alias = runner(
        "-I",
        "-c",
        "import sys; assert 'pypoe' not in sys.modules; import PyPoE.wiki.api, pypoe.wiki.api; assert PyPoE.wiki.api is pypoe.wiki.api",
        launcher=(sys.executable,),
    )
    assert not bool(alias.stderr)
    with chdir(runner.work), patch.dict(os.environ, runner.env, clear=True):
        for task in (
            "start",
            "tui",
            "wiki",
            "build",
            "unique",
            "config",
            "table",
            "wiki compare",
        ):
            stdout, stderr = StringIO(), StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                assert main_cli(["help", *task.split()]) == 0, task
            assert stdout.getvalue().startswith(f"Usage: pypoe {task}"), stdout.getvalue()
            assert not bool(stderr.getvalue()), stderr.getvalue()

    for words, hint in (
        (("gem", "check", "--fail-on-change"), "requires --baseline"),
        (("gem", "inspect", "Spark", "--base-revision", "123"), "requires --article"),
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
        (("item", "find", "bow", "--game", "1"), "PoE 2 only"),
        (("help", "--offline"), "help expects command names"),
    ):
        rejected = runner(*words, expected_status=2)
        assert not bool(rejected.stdout), rejected
        assert hint in rejected.stderr, rejected
        assert "Did you mean" not in rejected.stderr, rejected


def _check_tui_and_parquet(runner: _Runner) -> None:
    help_text = runner("tui", "--help").stdout
    assert "tui table" in help_text
    assert "--data-dir DIR" in runner("help", "tui", "table").stdout
    for view in ((), ("table", "--data-dir", ".")):
        rejected = runner("tui", *view, expected_status=1)
        assert not bool(rejected.stdout), rejected
        assert "Traceback" not in rejected.stderr, rejected
        if find_spec("textual") is None:
            assert "uv run --locked --no-dev --extra tui pypoe tui" in rejected.stderr
            assert 'python -m pip install ".[tui]"' in rejected.stderr
        else:
            assert "interactive terminal" in rejected.stderr

    if find_spec("pyarrow") is None:
        parquet = (
            "table",
            "export",
            "ItemClasses",
            "--format",
            "parquet",
            "--output-dir",
            "tables",
        )
        missing = runner(*parquet, expected_status=1)
        assert not bool(missing.stdout)
        assert not (runner.work / "tables").exists()
        for command in (
            'uv tool install --force ".[parquet]"',
            'python -m pip install ".[parquet]"',
            "uv run --locked --no-dev --extra parquet pypoe",
        ):
            assert command in missing.stderr, missing.stderr


def _check_site_and_schema(runner: _Runner) -> None:
    _ = runner("site", "export")
    site = runner.work / "poe2wiki-site"
    manifest = msgspec.json.Decoder(_Manifest).decode(
        (site / "site.json").read_text(encoding="utf-8")
    )
    entries = {entry["path"]: entry for entry in manifest["assets"]}
    assert entries.keys() >= SITE_ASSETS, SITE_ASSETS - entries.keys()
    packaged_site = files("pypoe").joinpath("wiki", "poe2", "site")
    for name, entry in entries.items():
        assert entry["status"] == "packaged", entry
        assert entry["revision"] is None, entry
        payload = (site / name).read_bytes()
        assert sha256(payload).hexdigest() == entry["sha256"], name
        source = packaged_site.joinpath(name).read_text(encoding="utf-8").rstrip()
        assert payload == source.encode("utf-8"), name

    assert runner("schema", "generate", "schema.json", "-o", "schema.py") is not None
    generated = (runner.work / "schema.py").read_text(encoding="utf-8")
    assert "Specification(" in generated


def _check_exports(runner: _Runner, home: Path) -> None:
    export = ("--quiet", "unique", "export", "Widowhail")
    draft = runner(*export)
    module = runner(*export, launcher=(sys.executable, "-I", "-m", "pypoe"))
    assert module.stdout == draft.stdout
    assert module.stderr == draft.stderr
    assert not bool(draft.stderr), draft.stderr
    assert draft.stdout.startswith("{{Item\n"), draft.stdout
    assert "|name = Widowhail" in " ".join(draft.stdout.split()), draft.stdout
    assert "jewel_limit" not in draft.stdout, draft.stdout
    guided = runner("start", stdin="\n\n\n")
    assert not bool(guided.stdout), guided.stdout
    assert "Selected Widowhail" in guided.stderr, guided.stderr
    assert (runner.work / "Widowhail.wiki").read_text(encoding="utf-8") == draft.stdout
    assert not bool(list(home.iterdir())), "Offline commands unexpectedly wrote user config"


def main() -> None:
    if not __debug__:
        raise RuntimeError("The wheel smoke tests require Python assertions. Remove -O.")
    wrapper = _check_distribution()
    with TemporaryDirectory() as workdir:
        work = Path(workdir)
        home = work / "home"
        home.mkdir()
        _ = (work / "schema.json").write_text('{"tables": []}', encoding="utf-8")
        env = dict(os.environ, HOME=str(home), APPDATA=str(home), USERPROFILE=str(home))
        cleared = {"PYTHONPATH", "PYPOE2_DATA_DIR", "PYPOE_BOT_USER", "PYPOE_BOT_PASSWORD"}
        env = {key: value for key, value in env.items() if key not in cleared}
        env.update(PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8")
        runner = _Runner(wrapper, work, env)
        _check_help(runner)
        _check_tui_and_parquet(runner)
        _check_site_and_schema(runner)
        _check_exports(runner, home)

    print(f"PyPoE {pypoe.__version__}: installed CLI and bundled resources work")


if __name__ == "__main__":
    main()
