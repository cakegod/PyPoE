"""Path of Exile game data and wiki tools."""

import os
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TYPE_CHECKING

__all__ = ["APP_DIR", "DATA_DIR", "DIR"]

if TYPE_CHECKING:
    APP_DIR: str

try:
    __version__ = version("PyPoE")
except PackageNotFoundError:
    # A source checkout need not be installed as a distribution.
    __version__ = "0+unknown"

DIR = str(Path(__file__).resolve().parent)
DATA_DIR = str(Path(DIR) / "resources")


def get_app_dir() -> str:
    """Resolve the legacy CLI directory without touching the filesystem.

    Returns:
        The absolute directory path.
    """
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if bool(appdata) else Path.home() / "AppData" / "Roaming"
        return str(base / "PyPoE")
    return str(Path.home() / ".PyPoE")


def __getattr__(name: str) -> str:
    # Keep the exported path available without resolving HOME on import.
    if name == "APP_DIR":
        return get_app_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


_get_app_dir = get_app_dir
