"""
Exporter Core

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/core.py                                       |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Exporter main function(s) and entry point.

The following calls are equivalent:

.. code-block:: none

    pypoe_exporter
    python PyPoE/cli/exporter/core.py


Agreement
===============================================================================

See PyPoE/LICENSE

Documentation
===============================================================================

.. autofunction:: main
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import argparse
import sys
import traceback
import warnings

from colorama import colorama_text

from PyPoE.cli.core import Msg, OutputHook, console, run
from PyPoE.cli.exporter import config, load_config
from PyPoE.cli.exporter.dat.parsers.json import JSONExportHandler
from PyPoE.cli.exporter.poe2wiki.core import WikiHandler as WikiHandler2
from PyPoE.cli.exporter.wiki.core import WikiHandler
from PyPoE.cli.handler import ConfigHandler, SetupHandler
from PyPoE.poe import constants

# self
from PyPoE.shared.config.validator import IntEnumValidator

# 3rd party


# =============================================================================
# Classes
# =============================================================================


# =============================================================================
# Functions
# =============================================================================


HELP_EXAMPLES = {
    "poe2wiki": "pypoe_exporter poe2wiki all --wiki-dry-run",
    "poe2wiki all": "pypoe_exporter poe2wiki all --wiki-dry-run",
    "poe2wiki items": "pypoe_exporter poe2wiki items item rowid 0 5 --print",
    "poe2wiki items item": "pypoe_exporter poe2wiki items item rowid 0 5 --print",
    "poe2wiki items item rowid": "pypoe_exporter poe2wiki items item rowid 0 5 --print",
    "poe2wiki items item name": (
        'pypoe_exporter poe2wiki items item name "Blacksmith\'s Whetstone" --print'
    ),
    "poe2wiki items item filter": (
        'pypoe_exporter poe2wiki items item filter --filter-id "Metadata/Items/Currency" --print'
    ),
    "poe2wiki skill": "pypoe_exporter poe2wiki skill by_gem name Fireball --print",
    "poe2wiki skill by_gem": "pypoe_exporter poe2wiki skill by_gem name Fireball --print",
    "poe2wiki skill by_name": "pypoe_exporter poe2wiki skill by_name Fireball --print",
    "poe2wiki skill by_row": "pypoe_exporter poe2wiki skill by_row 0 5 --print",
    "poe2wiki skill by_id": "pypoe_exporter poe2wiki skill by_id FireballPlayer --print",
    "poe2wiki mods": "pypoe_exporter poe2wiki mods rowid 0 5 --print",
    "poe2wiki mods rowid": "pypoe_exporter poe2wiki mods rowid 0 5 --print",
    "poe2wiki passive": "pypoe_exporter poe2wiki passive passive rowid 0 5 --print",
    "poe2wiki passive passive rowid": ("pypoe_exporter poe2wiki passive passive rowid 0 5 --print"),
    "poe2wiki passive alternate rowid": (
        "pypoe_exporter poe2wiki passive alternate rowid 0 5 --print"
    ),
    "poe2wiki area": "pypoe_exporter poe2wiki area rowid 0 5 --print",
    "poe2wiki area rowid": "pypoe_exporter poe2wiki area rowid 0 5 --print",
    "poe2wiki incursion": "pypoe_exporter poe2wiki incursion rooms rowid 0 5 --print",
    "poe2wiki incursion rooms rowid": ("pypoe_exporter poe2wiki incursion rooms rowid 0 5 --print"),
    "poe2wiki lua": "pypoe_exporter poe2wiki lua keywords --print",
    "poe2wiki lua ot": "pypoe_exporter poe2wiki lua ot --print",
    "poe2wiki lua minimap": "pypoe_exporter poe2wiki lua minimap --print",
    "poe2wiki lua monster": "pypoe_exporter poe2wiki lua monster --print",
    "poe2wiki lua packs": "pypoe_exporter poe2wiki lua packs --print",
    "poe2wiki lua keywords": "pypoe_exporter poe2wiki lua keywords --print",
    "poe2wiki lua tags": "pypoe_exporter poe2wiki lua tags --print",
    "poe2wiki lua gemtags": "pypoe_exporter poe2wiki lua gemtags --print",
    "poe2wiki ascendancy": "pypoe_exporter poe2wiki ascendancy name Deadeye Titan -w --wiki-dry-run",
    "poe2wiki ascendancy id": "pypoe_exporter poe2wiki ascendancy id Ranger1 -w --wiki-dry-run",
    "poe2wiki ascendancy name": (
        "pypoe_exporter poe2wiki ascendancy name Deadeye Titan -w --wiki-dry-run"
    ),
    "poe2wiki ascendancy rowid": (
        "pypoe_exporter poe2wiki ascendancy rowid 0 37 -w --wiki-dry-run"
    ),
    "wiki": 'pypoe_exporter wiki items item name "Silver Flask" --print',
    "wiki items item rowid": "pypoe_exporter wiki items item rowid 0 5 --print",
    "wiki mods rowid": "pypoe_exporter wiki mods rowid 0 5 --print",
    "dat": "pypoe_exporter dat json out.json --files Data/Balance/BaseItemTypes.datc64",
    "dat json": "pypoe_exporter dat json out.json --files Data/Balance/BaseItemTypes.datc64",
    "setup": "pypoe_exporter setup perform",
    "config": "pypoe_exporter config",
    "config show": "pypoe_exporter config show",
    "config get": "pypoe_exporter config get poe2_data_dir",
    "config set": "pypoe_exporter config set poe2_data_dir /data/0.5.5.10",
}


def _add_help_examples(parser):
    """Ensure every command has a working example in its --help text."""
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for child in action.choices.values():
            _add_help_examples(child)

    if parser.epilog:
        return
    command = parser.prog
    if command.startswith("pypoe_exporter "):
        command = command[len("pypoe_exporter ") :]
    example = HELP_EXAMPLES.get(command)
    if example is None:
        example = parser.prog + " --help"
    parser.epilog = "Example:\n  " + example
    parser.formatter_class = argparse.RawDescriptionHelpFormatter


def setup_config():
    if "version" in config.optionspec:
        return

    config.validator.functions.update(
        {
            "is_version": IntEnumValidator(
                enum=constants.VERSION,
            ),
            "is_distributor": IntEnumValidator(
                enum=constants.DISTRIBUTOR,
            ),
        }
    )

    config.add_option("version", "is_version(default=%s)" % constants.VERSION.DEFAULT.value)
    config.add_option(
        "distributor", "is_distributor(default=%s)" % constants.DISTRIBUTOR.DEFAULT.value
    )
    config.add_option(
        "ggpk_path", 'is_directory(default="", exists=True, allow_empty=True, allow_http=True)'
    )
    config.add_option(
        "language",
        'option("English", "French", "German", "Portuguese",'
        '"Russian", "Spanish", "Thai", "Simplified Chinese",'
        '"Traditional Chinese", "Korean", default="English")',
    )


def main():
    """Run the exporter with CLI-only color and warning settings."""
    with colorama_text(), warnings.catch_warnings():
        warnings.simplefilter("default", DeprecationWarning)
        OutputHook(warnings.showwarning)
        _main()


def _main():
    main_parser = argparse.ArgumentParser(
        prog="pypoe_exporter",
        description=(
            "Export Path of Exile data. PoE 2 wiki builders are under poe2wiki; "
            "run one builder with --help for an example."
        ),
        epilog=(
            "Examples:\n"
            "  pypoe_exporter poe2wiki all --wiki-dry-run\n"
            "  pypoe_exporter poe2wiki ascendancy name Deadeye Titan -w --wiki-dry-run\n"
            "  pypoe_exporter config\n"
            "  pypoe_exporter --help"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    main_parser.add_argument(
        "--debug", action="store_true", help="Show a traceback when a command fails"
    )
    main_sub = main_parser.add_subparsers()

    try:
        load_config()
        setup_config()
        dat_parser = main_sub.add_parser("dat", help=".dat export")
        dat_parser.set_defaults(func=lambda args: dat_parser.print_help())
        JSONExportHandler(dat_parser.add_subparsers(help="Export type"))
        WikiHandler(main_sub)
        WikiHandler2(main_sub)
        # In that order..
        SetupHandler(main_sub, config)
        ConfigHandler(main_sub, config)
    except Exception as exc:
        if "--debug" in sys.argv[1:]:
            console(traceback.format_exc(), msg=Msg.error)
        else:
            console("Config error: %s: %s" % (type(exc).__name__, exc), msg=Msg.error)
        raise SystemExit(1)

    main_parser.add_argument("--quiet", action="store_true")
    main_parser.add_argument("--mem", type=int, help="Memory limit in bytes (linux only)")

    _add_help_examples(main_parser)

    # Execute
    run(main_parser, config)


if __name__ == "__main__":
    main()
