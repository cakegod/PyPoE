"""Call the Goose build manager from remaining Python workflows."""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - local Goose executable, no shell
import sys
from pathlib import Path

from pypoe.game.source.builds import PatchVersion


def run(*args: str, report: bool = False) -> subprocess.CompletedProcess[str]:
    program = (
        os.environ.get("PYPOE_NATIVE") or Path(__file__).resolve().parents[3] / ".cache/goose/pypoe"
    )
    try:
        result = subprocess.run([program, *args], capture_output=True, text=True, check=False)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed executable, arguments passed verbatim
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Build the Goose CLI with 'make build' or set PYPOE_NATIVE to its path."
        ) from exc
    if report:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
    return result


def latest_build(game: int) -> PatchVersion:
    result = run("web-worker", "1/latest" if game == 1 else "latest")
    if result.returncode:
        raise RuntimeError(result.stderr)
    return PatchVersion(json.loads(result.stdout))


def download(source: tuple[int, str], name: str, path: Path) -> None:
    game, patch = source
    result = run("bundle-worker", str(game), patch, name, str(path))
    if result.returncode:
        raise RuntimeError(result.stderr)
