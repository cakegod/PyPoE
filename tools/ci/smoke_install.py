"""Exercise the installed distribution outside the source checkout."""

import json
import os
import subprocess
import sys
from contextlib import chdir, redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.metadata import distribution
from importlib.resources import files
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import PyPoE

SITE_ASSETS = {
    "Item.lua",
    "Skill.lua",
    "PyPoE.lua",
    "Game-data.wiki",
    "gem-sections.css",
}


def main():
    dist = distribution("PyPoE")
    assert PyPoE.__version__ == dist.version, "Runtime and installed versions differ"
    installed_module = Path(str(dist.locate_file("PyPoE/__init__.py"))).resolve()
    assert Path(PyPoE.__file__).resolve() == installed_module, (
        "PyPoE did not import from the installed distribution"
    )
    scripts = {entry.name: entry for entry in dist.entry_points if entry.group == "console_scripts"}
    assert set(scripts) == {"pypoe"}
    entrypoint = scripts["pypoe"].load()
    wrapper = Path(sys.executable).with_name("pypoe.exe" if os.name == "nt" else "pypoe")
    assert wrapper.is_file(), f"Missing installed console script at {wrapper}"

    resources = files("PyPoE")
    for relative in (
        "resources/poe2/poe2db_uniques.json",
        "resources/poe2/custom_descriptions.txt",
        *(f"wiki/poe2/site/{name}" for name in sorted(SITE_ASSETS)),
    ):
        assert resources.joinpath(*relative.split("/")).is_file(), f"Missing {relative}"

    with TemporaryDirectory() as workdir:
        work = Path(workdir)
        home = work / "home"
        home.mkdir()
        (work / "schema.json").write_text('{"tables": []}', encoding="utf-8")
        env = dict(os.environ, HOME=str(home), APPDATA=str(home), USERPROFILE=str(home))
        for variable in ("PYTHONPATH", "PYPOE2_DATA_DIR", "PYPOE_BOT_USER", "PYPOE_BOT_PASSWORD"):
            env.pop(variable, None)
        env.update(PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8")

        def run(*args, stdin="", launcher=(wrapper,), expected_status=0):
            result = subprocess.run(
                [*launcher, *args],
                cwd=work,
                env=env,
                input=stdin,
                capture_output=True,
                encoding="utf-8",
                timeout=30,
            )
            assert result.returncode == expected_status, (args, result.stdout, result.stderr)
            return result

        # Exercise the actual wrapper, plus the installed entry point's lazy routes.
        version = run("--version")
        assert version.stdout == f"PyPoE {dist.version}\n" and not version.stderr
        with chdir(work), patch.dict(os.environ, env, clear=True):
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
                    assert entrypoint(["help", *task.split()]) == 0, task
                assert stdout.getvalue().startswith(f"Usage: pypoe {task}"), stdout.getvalue()
                assert not stderr.getvalue(), stderr.getvalue()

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
            rejected = run(*words, expected_status=2)
            assert not rejected.stdout and hint in rejected.stderr, rejected
            assert "Did you mean" not in rejected.stderr, rejected

        assert "tui table" in run("tui", "--help").stdout
        assert "--data-dir DIR" in run("help", "tui", "table").stdout
        for view in ((), ("table", "--data-dir", ".")):
            rejected = run("tui", *view, expected_status=1)
            assert not rejected.stdout and "Traceback" not in rejected.stderr, rejected
            if find_spec("textual") is None:
                assert "uv run --locked --no-dev --extra tui pypoe tui" in rejected.stderr
                assert 'python -m pip install ".[tui]"' in rejected.stderr
            else:
                assert "interactive terminal" in rejected.stderr

        # A base install should explain how to add Parquet before looking for game data.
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
            missing = run(*parquet, expected_status=1)
            assert not missing.stdout and not (work / "tables").exists()
            for command in (
                'uv tool install --force ".[parquet]"',
                'python -m pip install ".[parquet]"',
                "uv run --locked --no-dev --extra parquet pypoe",
            ):
                assert command in missing.stderr, missing.stderr

        run("site", "export")
        site = work / "poe2wiki-site"
        manifest = json.loads((site / "site.json").read_text(encoding="utf-8"))
        entries = {entry["path"]: entry for entry in manifest["assets"]}
        assert entries.keys() >= SITE_ASSETS, SITE_ASSETS - entries.keys()
        packaged_site = resources.joinpath("wiki", "poe2", "site")
        for name, entry in entries.items():
            assert entry["status"] == "packaged" and entry["revision"] is None, entry
            payload = (site / name).read_bytes()
            assert sha256(payload).hexdigest() == entry["sha256"], name
            source = packaged_site.joinpath(name).read_text(encoding="utf-8").rstrip()
            assert payload == source.encode("utf-8"), name

        run("schema", "generate", "schema.json", "-o", "schema.py")
        assert "Specification(" in (work / "schema.py").read_text(encoding="utf-8")

        export = ("--quiet", "unique", "export", "Widowhail")
        draft = run(*export)
        module = run(*export, launcher=(sys.executable, "-I", "-m", "PyPoE"))
        assert (module.stdout, module.stderr) == (draft.stdout, draft.stderr)
        assert not draft.stderr, draft.stderr
        assert draft.stdout.startswith("{{Item\n"), draft.stdout
        assert "|name = Widowhail" in " ".join(draft.stdout.split()), draft.stdout
        guided = run("start", stdin="\n\n\n")
        assert not guided.stdout, guided.stdout
        assert "Selected Widowhail" in guided.stderr, guided.stderr
        assert (work / "Widowhail.wiki").read_text(encoding="utf-8") == draft.stdout
        assert not list(home.iterdir()), "Offline commands unexpectedly wrote user config"

    print(f"PyPoE {PyPoE.__version__}: installed CLI and bundled resources work")


if __name__ == "__main__":
    main()
