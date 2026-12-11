"""CLI entry points for ``pypoe`` and the legacy ``pypoe_exporter``."""

import argparse
import warnings
from pathlib import Path

from colorama import colorama_text

from PyPoE import __version__
from PyPoE.cli import fetch
from PyPoE.cli.commands import ConfigHandler, SetupHandler
from PyPoE.cli.console import OutputHook, run
from PyPoE.cli.export_config import OPTIONS, config, load_config
from PyPoE.cli.export_config import setup_config as setup_config
from PyPoE.cli.quick_export import add_quick_exports
from PyPoE.game.schemas.generator import import_schema
from PyPoE.table_export.command import add_list_parser
from PyPoE.table_export.json import JSONExportHandler
from PyPoE.table_export.parquet import ParquetExportHandler
from PyPoE.wiki.poe1.command import WikiHandler
from PyPoE.wiki.poe2.command import WikiHandler as WikiHandler2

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
    "poe2wiki skill": "pypoe_exporter poe2wiki skill by_gem Fireball --print",
    "poe2wiki skill by_gem": "pypoe_exporter poe2wiki skill by_gem Fireball --print",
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
    "poe2wiki uniques": 'pypoe_exporter poe2wiki uniques --name "Widowhail" --print',
    "dat": "pypoe_exporter dat list --poe2 ItemClasses",
    "dat list": "pypoe_exporter dat list --poe2 ItemClasses",
    "dat json": "pypoe_exporter dat json out/items.json --poe2 --files BaseItemTypes",
    "dat parquet": "pypoe_exporter dat parquet out --poe2 --files ItemClasses",
    "setup perform": "pypoe_exporter setup perform",
    "config show": "pypoe_exporter config show",
    "config get": "pypoe_exporter config get language --raw",
    "config set": "pypoe_exporter config set poe2_data_dir /data/0.5.5.10",
    "config unset": "pypoe_exporter config unset poe2_data_dir",
}


def _add_help_examples(parser, program):
    """Use runnable examples, with the name of the entry point being used."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                _add_help_examples(child, program)

    if parser.epilog:
        parser.epilog = parser.epilog.replace("pypoe_exporter ", program + " ")
    elif example := HELP_EXAMPLES.get(parser.prog.removeprefix(program + " ")):
        parser.epilog = "Example:\n  " + example.replace("pypoe_exporter ", program + " ")
        parser.formatter_class = argparse.RawDescriptionHelpFormatter


def main(argv=None):
    """Run the legacy exporter entry point."""
    return _main(argv, unified=False)


def main_cli(argv=None):
    """Run all PyPoE commands through one entry point."""
    return _main(argv, unified=True)


def _build_parser(unified):
    prog = "pypoe" if unified else "pypoe_exporter"
    main_parser = argparse.ArgumentParser(
        prog=prog,
        description="Read and export Path of Exile game data.",
        epilog=(
            (
                "Start here:\n"
                "  pypoe unique Widowhail          # try it offline, no game data needed\n"
                "  pypoe fetch --poe2              # get data for gem and item exports\n"
                '  pypoe gem "Falling Thunder"     # print wiki markup\n\n'
                "More workflows: pypoe dat --help (batch tables), pypoe poe2wiki --help (wiki tools),\n"
                "pypoe wiki --help (PoE 1), pypoe config --help (settings).\n"
            )
            if unified
            else f"Run '{prog} COMMAND --help' for command options."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    main_parser.set_defaults(needs_config=False)
    main_parser.add_argument("--version", action="version", version=f"PyPoE {__version__}")
    main_parser.add_argument("--debug", action="store_true", help="Show a traceback on failure")
    main_parser.add_argument("--quiet", action="store_true", help="Hide progress and warnings")
    main_parser.add_argument(
        "--mem", type=int, metavar="MIB", help="Memory limit in MiB (Linux only)"
    )
    main_parser.add_argument(
        "--config", type=Path, metavar="PATH", help="Use a different exporter config file"
    )
    main_sub = main_parser.add_subparsers(title="commands", metavar="COMMAND")

    if unified:
        add_quick_exports(main_sub)
        fetch_parser = main_sub.add_parser("fetch", help="Download or verify a patch cache")
        fetch.add_arguments(fetch_parser)
        fetch_parser.set_defaults(func=fetch.handle)
        schema_parser = main_sub.add_parser(
            "schema", help="Generate a DAT schema from a JSON specification"
        )
        import_schema.add_arguments(schema_parser, require_output=True)
        schema_parser.set_defaults(func=import_schema.generate)
    dat_parser = main_sub.add_parser("dat", help="List or export game data tables")
    dat_parser.set_defaults(func=lambda args: dat_parser.print_help())
    formats = dat_parser.add_subparsers(title="commands", metavar="FORMAT")
    add_list_parser(formats)
    JSONExportHandler(formats)
    ParquetExportHandler(formats)
    for handler in (WikiHandler(main_sub), WikiHandler2(main_sub)):
        handler.parser.set_defaults(needs_config=False)
        for action in handler.parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for child in action.choices.values():
                    child.set_defaults(needs_config=True)
    SetupHandler(main_sub, config)
    config_handler = ConfigHandler(
        main_sub, config, {key: doc for key, (_, doc) in OPTIONS.items()}
    )
    config_handler.parser.set_defaults(needs_config=True)
    _add_help_examples(main_parser, prog)
    return main_parser


def _main(argv=None, *, unified=False):
    parser = _build_parser(unified)
    args = parser.parse_args(argv)
    if getattr(args, "wiki_diff", False) and not (args.wiki and args.dry_run):
        parser.error("--wiki-diff requires --wiki --wiki-dry-run; a diff must not publish changes")

    def prepare():
        needs_config = args.needs_config(args) if callable(args.needs_config) else args.needs_config
        if needs_config:
            load_config(args.config)
            setup_config()

    original_formatter = warnings.formatwarning
    with colorama_text(), warnings.catch_warnings():
        warnings.simplefilter("default", DeprecationWarning)
        OutputHook(warnings.showwarning)
        try:
            return run(parser, args, prepare)
        finally:
            # OutputHook also changes the formatter, not just showwarning.
            warnings.formatwarning = original_formatter


if __name__ == "__main__":
    raise SystemExit(main())
