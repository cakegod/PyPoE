"""Command-line exporters for Path of Exile game data."""

import os

from PyPoE import APP_DIR

__all__ = ["CONFIG_PATH", "config"]

CONFIG_PATH = os.path.join(APP_DIR, "exporter.conf")


def __getattr__(name):
    # Preserve the historical import for integrations using the default profile.
    if name == "config":
        from PyPoE.cli.exporter.settings import get_default_config

        return get_default_config()
    raise AttributeError(name)
