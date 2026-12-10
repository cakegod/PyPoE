"""
Library init

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/__init__.py                                                |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Library Init

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

import os
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

__all__ = ["APP_DIR", "DIR", "DATA_DIR"]

try:
    __version__ = version("PyPoE")
except PackageNotFoundError:
    # A source checkout need not be installed as a distribution.
    __version__ = "0+unknown"

DIR = str(Path(__file__).resolve().parent)
DATA_DIR = os.path.join(DIR, "_data")


def _get_app_dir():
    """Resolve the legacy CLI directory without touching the filesystem."""
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return str(base / "PyPoE")
    return str(Path.home() / ".PyPoE")


def __getattr__(name):
    # Keep the exported path available without resolving HOME on import.
    if name == "APP_DIR":
        return _get_app_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
