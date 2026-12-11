"""Persistent settings shared by the exporters."""

import argparse
from pathlib import Path

from configobj import ConfigObjError, Section

from PyPoE import _get_app_dir
from PyPoE.cli.configuration import ConfigError, ConfigHelper, ConfigKey
from PyPoE.game import constants
from PyPoE.support.config.validator import IntEnumValidator

__all__ = ["CONFIG_PATH", "OPTIONS", "config"]

CONFIG_PATH: str  # Resolved lazily by __getattr__.

# All exporter modules share this object; keep it in memory until the CLI runs.
config = ConfigHelper(infile=[])

_DATA_PATH = (
    'is_directory(default="", exists=True, allow_empty=True, allow_http=True, make_absolute=True)'
)
OPTIONS: dict[ConfigKey, tuple[str, str]] = {
    ConfigKey.VERSION: (
        f"is_version(default={constants.VERSION.DEFAULT.value})",
        "Default PoE 1 DAT schema and installation type",
    ),
    ConfigKey.DISTRIBUTOR: (
        f"is_distributor(default={constants.DISTRIBUTOR.DEFAULT.value})",
        "Windows installation lookup (PoE 1)",
    ),
    ConfigKey.GGPK_PATH: (_DATA_PATH, "Game directory for PoE 1"),
    ConfigKey.POE2_DATA_DIR: (_DATA_PATH, "Game or fetched patch directory for PoE 2"),
    ConfigKey.LANGUAGE: (
        (
            'option("English", "French", "German", "Portuguese", "Russian", "Spanish", '
            '"Thai", "Simplified Chinese", "Traditional Chinese", "Korean", default="English")'
        ),
        "Language for game data",
    ),
    ConfigKey.OUT_DIR: (
        "is_directory(exists=True, make_absolute=True)",
        "Destination for local wiki files",
    ),
    ConfigKey.TEMP_DIR: (
        "is_directory(exists=True, make_absolute=True)",
        "Legacy PoE 1 wiki workspace",
    ),
}


def _config_path() -> Path:
    return Path(_get_app_dir()) / "exporter.conf"


def __getattr__(name: str) -> str:
    if name == "CONFIG_PATH":
        return str(_config_path())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def load_config(path: Path | None = None) -> None:
    """Load settings without creating a file, retaining the shared object."""
    resolved = path.expanduser().absolute() if path is not None else _config_path()
    try:
        if resolved.exists() and not resolved.is_file():
            raise ConfigError("expected a file, not a directory or special path")
        config.clear()
        config.__init__(infile=str(resolved), encoding="utf-8")
        for name in ("Config", "Setup"):
            if not isinstance(config[name], Section):
                raise ConfigError(f"{name} must be a section (write [{name}] on its own line)")
    except (OSError, ValueError, ConfigObjError) as exc:
        raise ConfigError(
            f"Could not read config {resolved}: {exc}\nUse --config PATH to select another file."
        ) from exc


def setup_config() -> None:
    """Register settings and expose defaults without requiring optional paths."""
    if ConfigKey.VERSION in config.optionspec:
        return
    config.validator.functions.update(
        is_version=IntEnumValidator(enum=constants.VERSION).__call__,
        is_distributor=IntEnumValidator(enum=constants.DISTRIBUTOR).__call__,
    )
    for key, (spec, _) in OPTIONS.items():
        config.add_option(key, spec)
    config.register_setup(ConfigKey.TEMP_DIR, _setup_workspace)
    config.add_setup_variable(ConfigKey.TEMP_DIR, "hash", 'string(default="")')
    config.add_setup_listener(ConfigKey.VERSION, _invalidate_workspace)
    config.add_setup_listener(ConfigKey.GGPK_PATH, _invalidate_workspace)
    config.validate(config.validator, preserve_errors=True)


def _setup_workspace(args: argparse.Namespace) -> None:
    config.get_option(ConfigKey.TEMP_DIR, safe=False)


def _invalidate_workspace(key: ConfigKey, value: object, old_value: object) -> None:
    if value != old_value:
        config.set_setup_variable(ConfigKey.TEMP_DIR, "performed", False)
