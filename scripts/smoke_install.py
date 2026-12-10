"""Exercise the installed distribution outside the source checkout."""

import os
import subprocess
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import PyPoE


def main():
    assert PyPoE.__version__ == version("PyPoE"), "Runtime and installed versions differ"
    resources = files("PyPoE")
    for resource in (
        "cli/exporter/poe2wiki/data/poe2db_uniques.json",
        "_data/poe2wiki/custom_descriptions.txt",
        "poe/file/specification/generation/template.py",
    ):
        assert resources.joinpath(*resource.split("/")).is_file(), f"Missing {resource}"

    with TemporaryDirectory() as workdir:
        home = Path(workdir) / "home"
        home.mkdir()
        env = dict(os.environ, HOME=str(home), APPDATA=str(home))
        env.pop("PYTHONPATH", None)
        env.pop("PYPOE2_DATA_DIR", None)
        for command in (("pypoe_fetch", "--help"), ("pypoe_schema_import", "--help")):
            subprocess.run(command, cwd=workdir, env=env, check=True, stdout=subprocess.DEVNULL)
        result = subprocess.run(
            ["pypoe_exporter", "poe2wiki", "uniques", "--name", "Widowhail", "--print"],
            cwd=workdir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "|name = Widowhail" in " ".join(result.stdout.split()), result.stdout
    print(f"PyPoE {PyPoE.__version__}: installed CLI and bundled resources work")


if __name__ == "__main__":
    main()
