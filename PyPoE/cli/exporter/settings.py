"""Exporter configuration shared by the DAT, wiki and setup commands."""

import os
from functools import cache

from PyPoE.cli.config import ConfigHelper
from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter import CONFIG_PATH
from PyPoE.poe.constants import DISTRIBUTOR, VERSION
from PyPoE.shared.config.validator import IntEnumValidator


def create_config(path=CONFIG_PATH) -> ConfigHelper:
    """Load an independent exporter profile. Only mutating commands save it."""
    config = ConfigHelper(infile=os.fspath(path), encoding="utf-8")
    config.validator.functions.update(
        is_version=IntEnumValidator(enum=VERSION),
        is_distributor=IntEnumValidator(enum=DISTRIBUTOR),
    )
    config.add_option("version", f"is_version(default={VERSION.DEFAULT.value})")
    config.add_option("distributor", f"is_distributor(default={DISTRIBUTOR.DEFAULT.value})")
    config.add_option(
        "ggpk_path", 'is_directory(default="", exists=True, allow_empty=True, allow_http=True)'
    )
    config.add_option(
        "language",
        'option("English", "French", "German", "Portuguese",'
        '"Russian", "Spanish", "Thai", "Simplified Chinese",'
        '"Traditional Chinese", "Korean", default="English")',
    )
    config.add_option("temp_dir", "is_directory(exists=True, make_absolute=True)")
    config.add_option("out_dir", "is_directory(exists=True, make_absolute=True)")

    def invalidate_setup(key, value, old_value):
        if value != old_value:
            config.set_setup_variable("temp_dir", "performed", False)
            console(f'Setup needs to be performed due to changes to "{key}"', msg=Msg.warning)

    config.register_setup("temp_dir", ())
    config.add_setup_variable("temp_dir", "hash", 'string(default="")')
    config.add_setup_listener("version", invalidate_setup)
    config.add_setup_listener("ggpk_path", invalidate_setup)
    config.validate(config.validator)
    return config


@cache
def get_default_config() -> ConfigHelper:
    """Compatibility profile for direct parser usage outside the CLI."""
    return create_config()


def command_config(args) -> ConfigHelper:
    """Direct parser callers can omit the CLI's configuration namespace."""
    config = getattr(args, "config", None)
    return config if config is not None else get_default_config()
