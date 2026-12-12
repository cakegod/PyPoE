"""Exercise the installed distribution outside the source checkout."""

import os
import subprocess
from importlib.metadata import distribution, version
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import PyPoE


def main():
    assert PyPoE.__version__ == version("PyPoE"), "Runtime and installed versions differ"
    assert {e.name for e in distribution("PyPoE").entry_points if e.group == "console_scripts"} == {
        "pypoe"
    }
    resources = files("PyPoE")
    for resource in (
        "resources/poe2/poe2db_uniques.json",
        "resources/poe2/custom_descriptions.txt",
        "wiki/poe2/site/Item.lua",
        "wiki/poe2/site/Skill.lua",
        "wiki/poe2/site/PyPoE.lua",
        "wiki/poe2/site/Game-data.wiki",
        "wiki/poe2/site/gem-sections.css",
    ):
        assert resources.joinpath(*resource.split("/")).is_file(), f"Missing {resource}"

    with TemporaryDirectory() as workdir:
        home = Path(workdir) / "home"
        home.mkdir()
        env = dict(os.environ, HOME=str(home), APPDATA=str(home))
        env.pop("PYTHONPATH", None)
        env.pop("PYPOE2_DATA_DIR", None)
        (home / "schema.json").write_text('{"tables": []}', encoding="utf-8")
        for command in (
            ("pypoe", "--version"),
            ("pypoe", "start", "--help"),
            ("pypoe", "update", "--help"),
            ("pypoe", "update", "site"),
            ("pypoe", "data", "--help"),
            ("pypoe", "export", "--help"),
            ("pypoe", "settings", "--help"),
            ("pypoe", "data", "schema", "home/schema.json", "-o", "schema.py"),
        ):
            subprocess.run(command, cwd=workdir, env=env, check=True, stdout=subprocess.DEVNULL)
        assert "Specification(" in (Path(workdir) / "schema.py").read_text(encoding="utf-8")
        result = subprocess.run(
            ["pypoe", "--quiet", "export", "unique", "Widowhail"],
            cwd=workdir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "|name = Widowhail" in " ".join(result.stdout.split()), result.stdout
        subprocess.run(
            ["pypoe", "start"],
            cwd=workdir,
            env=env,
            input="\n\n\n",
            text=True,
            capture_output=True,
            check=True,
        )
        assert (Path(workdir) / "Widowhail.wiki").read_text(encoding="utf-8") == result.stdout
    print(f"PyPoE {PyPoE.__version__}: installed CLI and bundled resources work")


if __name__ == "__main__":
    main()
