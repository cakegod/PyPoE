"""Resource-first commands for the offline PoE 2 unique snapshot."""

import argparse
from pathlib import Path

from PyPoE.cli.arguments import CommandParser, UsageError, output_directory
from PyPoE.cli.contract import validate_unique_name
from PyPoE.support.names import NoNameMatches


def add_unique(commands: argparse._SubParsersAction) -> None:
    commands.add_parser(
        "unique",
        help="Find unique items and export drafts offline",
        configure=_configure,
        description="Use the included PoE2DB snapshot or select a local JSON file. No game installation required.",
        epilog="Examples:\n  pypoe unique find hail\n  pypoe unique export Widowhail",
    )


def _configure(resource: CommandParser) -> None:
    actions = resource.commands()
    find = actions.add_parser(
        "find",
        help="List matching unique names",
        description="Search current names and aliases. Omit the query to list every current name once.",
        epilog='Examples:\n  pypoe unique find hail\n  pypoe unique find "The Dancing Mirage"',
    )
    find.add_argument("query", nargs="?", default="", metavar="TEXT", help="Part of a name")
    find.set_defaults(func=_find)
    export = actions.add_parser(
        "export",
        help="Print or save exact unique drafts",
        description="Quote each complete name separately. Print wikitext by default. Existing files are never replaced.",
        epilog='Examples:\n  pypoe unique export -o Widowhail.wiki Widowhail\n  pypoe unique export --output-dir drafts "Vow of Naoma" Agnar',
    )
    export.add_argument("name", nargs="*", metavar="NAME", help="Exact name or known alias")
    export.add_argument("--all", action="store_true", help="Select every unique in the snapshot")
    export.add_argument(
        "--format",
        choices=("wikitext", "lua"),
        default="wikitext",
        help="Draft format (default: wikitext)",
    )
    target = export.add_mutually_exclusive_group()
    target.add_argument(
        "-o", "--output", type=Path, metavar="FILE", help="New file or - for stdout"
    )
    target.add_argument(
        "--output-dir",
        type=output_directory,
        metavar="DIR",
        help="New directory for one file per draft",
    )
    export.set_defaults(
        func=_export, kind="unique", game=2, find_hint="Find names with pypoe unique find TEXT."
    )
    for task in (find, export):
        task.add_argument(
            "--unique-snapshot",
            dest="unique_file",
            type=Path,
            metavar="FILE",
            help="Read this local PoE2DB JSON snapshot instead of the included copy",
        )


def _find(args: argparse.Namespace) -> None:
    from PyPoE.wiki.poe2.uniques import UniquesParser

    try:
        matches = UniquesParser(None, args).search(args.query)
    except NoNameMatches:
        return
    print("\n".join(matches))


def _export(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.export import _pages

    if bool(args.name) == args.all:
        raise UsageError("Give one or more exact unique names or use --all, not both.")
    try:
        for name in args.name:
            validate_unique_name(name)
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    args.split = args.output_dir is not None
    if args.split:
        args.output = args.output_dir
    return _pages(args, overwrite=False)
