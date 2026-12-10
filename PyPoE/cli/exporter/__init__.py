"""Compatibility namespace for the former exporter package."""

from PyPoE._compat import install
from PyPoE.cli import export_config
from PyPoE.cli.export_config import config
from PyPoE.cli.export_config import load_config as load_config

__all__ = ["CONFIG_PATH", "config"]

install()


def __getattr__(name):
    return getattr(export_config, name)
