"""GGPK User Interface Classes

Creates a qt User Interface to browse GGPK files.
"""

from pathlib import Path

from PyPoE import _get_app_dir
from PyPoE.cli.configuration import ConfigHelper

__all__ = ["CONFIG_PATH", "config"]

CONFIG_PATH: str  # Resolved lazily by __getattr__.

# All exporter modules share this object; keep it in memory until the CLI runs.
config = ConfigHelper(infile=[])


def _config_path():
    return Path(_get_app_dir()) / "exporter.conf"


def __getattr__(name):
    if name == "CONFIG_PATH":
        return str(_config_path())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def load_config():
    """Load persisted options at CLI startup, retaining the shared object."""
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    config.clear()
    config.__init__(infile=str(path))
