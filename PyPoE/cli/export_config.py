"""Persistent settings shared by the exporters."""

from pathlib import Path

from configobj import ConfigObjError, Section

from PyPoE import _get_app_dir
from PyPoE.cli.configuration import ConfigError, ConfigHelper
from PyPoE.game import constants
from PyPoE.support.config.validator import IntEnumValidator

__all__ = ["CONFIG_PATH", "config"]

CONFIG_PATH: str  # Resolved lazily by __getattr__.

# All exporter modules share this object; keep it in memory until the CLI runs.
config = ConfigHelper(infile=[])

_DATA_PATH = (
    'is_directory(default="", exists=True, allow_empty=True, allow_http=True, make_absolute=True)'
)
OPTIONS = {
    "version": (
        f"is_version(default={constants.VERSION.DEFAULT.value})",
        "Default DAT schema and PoE 1 installation type",
    ),
    "distributor": (
        f"is_distributor(default={constants.DISTRIBUTOR.DEFAULT.value})",
        "Windows installation lookup (PoE 1)",
    ),
    "ggpk_path": (_DATA_PATH, "Game directory for PoE 1"),
    "poe2_data_dir": (_DATA_PATH, "Game or fetched patch directory for PoE 2"),
    "language": (
        (
            'option("English", "French", "German", "Portuguese", "Russian", "Spanish", '
            '"Thai", "Simplified Chinese", "Traditional Chinese", "Korean", default="English")'
        ),
        "Language for game data",
    ),
    "out_dir": (
        "is_directory(exists=True, make_absolute=True)",
        "Destination for local wiki files",
    ),
    "temp_dir": ("is_directory(exists=True, make_absolute=True)", "Legacy PoE 1 wiki workspace"),
}


def _config_path():
    return Path(_get_app_dir()) / "exporter.conf"


def __getattr__(name):
    if name == "CONFIG_PATH":
        return str(_config_path())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def load_config(path: Path | None = None):
    """Load settings without creating a file, retaining the shared object."""
    path = path.expanduser().absolute() if path is not None else _config_path()
    try:
        if path.exists() and not path.is_file():
            raise ConfigError("expected a file, not a directory or special path")
        config.clear()
        config.__init__(infile=str(path), encoding="utf-8")
        for name in ("Config", "Setup"):
            if not isinstance(config[name], Section):
                raise ConfigError(f"{name} must be a section (write [{name}] on its own line)")
    except (OSError, ValueError, ConfigObjError) as exc:
        raise ConfigError(
            f"Could not read config {path}: {exc}\nUse --config PATH to select another file."
        ) from exc


def setup_config():
    """Register settings and expose defaults without requiring optional paths."""
    if "version" in config.optionspec:
        return
    config.validator.functions.update(
        is_version=IntEnumValidator(enum=constants.VERSION).__call__,
        is_distributor=IntEnumValidator(enum=constants.DISTRIBUTOR).__call__,
    )
    for key, (spec, _) in OPTIONS.items():
        config.add_option(key, spec)
    config.register_setup("temp_dir", _setup_workspace)
    config.add_setup_variable("temp_dir", "hash", 'string(default="")')
    config.add_setup_listener("version", _invalidate_workspace)
    config.add_setup_listener("ggpk_path", _invalidate_workspace)
    config.validate(config.validator, preserve_errors=True)


def _setup_workspace(args):
    config.get_option("temp_dir", safe=False)


def _invalidate_workspace(key, value, old_value):
    if value != old_value:
        config.set_setup_variable("temp_dir", "performed", False)
