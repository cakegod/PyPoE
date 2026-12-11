"""The PyPoE command line: one parser, organized by task."""

import argparse
import sys
import warnings
from collections.abc import Sequence
from pathlib import Path

from colorama import colorama_text

from PyPoE import __version__
from PyPoE.cli.console import run
from PyPoE.cli.data_paths import PatchVersion


class CommandParser(argparse.ArgumentParser):
    def __init__(
        self,
        *,
        prog: str | None = None,
        description: str | None = None,
        epilog: str | None = None,
        color: bool = True,
    ) -> None:
        super().__init__(
            prog=prog,
            description=description,
            epilog=epilog,
            allow_abbrev=False,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        # Python 3.14+ propagates this option to each subparser.
        if sys.version_info >= (3, 14):
            self.color = color
        options = self.add_argument_group("general options")
        options.add_argument(
            "--config", default=argparse.SUPPRESS, type=Path, help="Use a different settings file"
        )
        options.add_argument(
            "--debug",
            default=argparse.SUPPRESS,
            action="store_true",
            help="Show detailed data diagnostics and tracebacks",
        )
        options.add_argument(
            "-q",
            "--quiet",
            default=argparse.SUPPRESS,
            action="store_true",
            help="Hide progress messages",
        )
        options.add_argument(
            "--mem",
            default=argparse.SUPPRESS,
            type=int,
            metavar="MIB",
            help="Memory limit (Linux only)",
        )

    def commands(self) -> argparse._SubParsersAction:
        self.set_defaults(func=lambda args: self.print_help())
        return self.add_subparsers(title="commands", metavar="COMMAND")


def _update(args: argparse.Namespace) -> int:
    from PyPoE.cli.wiki_update import update

    return update(args)


def _parser() -> CommandParser:
    from PyPoE.cli.commands import ConfigHandler
    from PyPoE.cli.configuration import ConfigKey
    from PyPoE.cli.data_commands import add_data_commands
    from PyPoE.cli.export import add_exports
    from PyPoE.cli.export_config import OPTIONS, config

    parser = CommandParser(
        prog="pypoe",
        description="Update the PoE 2 wiki or export Path of Exile game data.",
        epilog=(
            "Start here:\n"
            "  pypoe update                       Review a PoE 2 wiki edit\n"
            "  pypoe export unique Widowhail      Try an offline export, no game data needed\n"
            "  pypoe data --help                  Find, download or verify game data"
        ),
    )
    parser.add_argument("--version", action="version", version=f"PyPoE {__version__}")
    commands = parser.commands()
    update = commands.add_parser(
        "update",
        help="Review and publish changes to existing PoE 2 item and gem articles",
        epilog='Examples:\n  pypoe update\n  pypoe update "Falling Thunder" --patch BUILD --preview',
    )
    update.set_defaults(func=_update)
    update.add_argument("pages", nargs="*", metavar="PAGE", help="Existing wiki page titles")
    update.add_argument(
        "--patch", type=PatchVersion.parse, metavar="BUILD", help="Exact PoE 2 build"
    )
    mode = update.add_mutually_exclusive_group()
    mode.add_argument(
        "--preview", action="store_true", help="Show the diff and exit without logging in"
    )
    mode.add_argument(
        "--save-plan",
        type=Path,
        metavar="FILE",
        help="Save the reviewed changes without publishing",
    )
    mode.add_argument(
        "--apply-plan",
        type=Path,
        metavar="FILE",
        help="Publish only the changes in this saved plan",
    )
    update.add_argument(
        "--field",
        action="append",
        metavar="NAME",
        help="Limit changes to a named Item field (repeatable)",
    )
    update.add_argument("--no-input", action="store_true", help="Never prompt")
    add_exports(commands)
    data = commands.add_parser("data", help="Download game data, find tables, or generate schemas")
    add_data_commands(data.commands())
    settings = {
        key: doc
        for key, (_, doc) in OPTIONS.items()
        if key not in {ConfigKey.OUT_DIR, ConfigKey.TEMP_DIR}
    }
    ConfigHandler(commands, config, settings)
    return parser


def main_cli(argv: Sequence[str] | None = None) -> int:
    from PyPoE.cli.export_config import load_config, setup_config

    parser = _parser()
    args = parser.parse_args(
        argv, argparse.Namespace(config=None, debug=False, quiet=False, mem=None)
    )

    def prepare() -> None:
        if getattr(args, "needs_config", False):
            load_config(args.config)
            setup_config()

    args.output_only = True  # Leave stdout for requested output; send progress to stderr.
    with colorama_text(), warnings.catch_warnings():
        if not args.debug:
            from PyPoE.game.formats.translations import (
                DuplicateIdentifierWarning,
                PartialTagMatchWarning,
            )
            from PyPoE.wiki.poe2.skills import UntranslatedSkillStatWarning

            for category in (
                DuplicateIdentifierWarning,
                PartialTagMatchWarning,
                UntranslatedSkillStatWarning,
            ):
                warnings.simplefilter("ignore", category)
        return run(parser, args, prepare)
