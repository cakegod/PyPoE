"""
GGPK User Interface Classes

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/__init__.py                                   |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Creates a qt User Interface to browse GGPK files.

Agreement
===============================================================================

See PyPoE/LICENSE
"""

from pathlib import Path

from PyPoE import _get_app_dir
from PyPoE.cli.config import ConfigHelper

__all__ = ["CONFIG_PATH", "config"]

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
