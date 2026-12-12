"""Build and run the PyPoE exporter command line."""

import argparse

from PyPoE.cli.core import run
from PyPoE.cli.exporter.dat import DatHandler
from PyPoE.cli.exporter.poe2wiki.core import WikiHandler as WikiHandler2
from PyPoE.cli.exporter.settings import create_config, get_default_config
from PyPoE.cli.exporter.wiki.core import WikiHandler
from PyPoE.cli.exporter.wiki_common.commands import CommandParser
from PyPoE.cli.handler import ConfigHandler, SetupHandler


def __getattr__(name):
    if name == "config":
        return get_default_config()
    raise AttributeError(name)


def setup_config():
    """Initialize the default profile used by callers of the legacy API."""
    return get_default_config()


def build_parser(config):
    """Assemble a command tree without opening game files or connecting to a wiki."""
    parser = argparse.ArgumentParser()
    parser.set_defaults(config=config)
    commands = parser.add_subparsers(parser_class=CommandParser)
    DatHandler(commands)
    WikiHandler(commands)
    WikiHandler2(commands)
    SetupHandler(commands, config)
    ConfigHandler(commands, config)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--mem", type=int, help="Memory limit in MiB (Linux only)")
    return parser


def main(argv=None, *, config=None):
    if config is None:
        config = create_config()
    run(build_parser(config), config, argv)


if __name__ == "__main__":
    main()
