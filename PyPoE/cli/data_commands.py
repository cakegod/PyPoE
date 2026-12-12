"""Commands for acquiring and locating game data, and generating schemas."""

import argparse
from pathlib import Path

from PyPoE.cli.data_paths import DEFAULT_BUILD, PatchVersion
from PyPoE.game.schemas.generator import import_schema
from PyPoE.support.names import matching_names
from PyPoE.table_export.command import list_tables


def add_game(parser: argparse.ArgumentParser, *, default: int = 2) -> None:
    parser.add_argument(
        "--game", type=int, choices=(1, 2), default=default, help=f"Game (default: {default})"
    )


def add_schema(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--schema",
        choices=("stable", "generated", "alpha", "beta", "poe2"),
        help="Override the DAT schema for the selected game",
    )


def _download(args: argparse.Namespace) -> int:
    from PyPoE.cli import fetch

    game = fetch.FetchGame(args.game)
    if args.patch is None and args.game == 1:
        raise ValueError("Give the exact PoE 1 build: pypoe data download BUILD --game 1")
    mode = (
        fetch.FetchMode.CHECK
        if args.check
        else fetch.FetchMode.FORCE
        if args.force
        else fetch.FetchMode.REUSE
    )
    patch = args.patch
    if patch is None:
        patch = DEFAULT_BUILD if args.check else fetch.latest_build(game)
        if patch != DEFAULT_BUILD:
            from PyPoE.cli.console import console

            console(f"Live PoE 2 build {patch.value}. Use --patch {patch.value} for exports.")
    request = fetch.FetchRequest(
        game,
        patch,
        (args.cache or game.cache_root).expanduser().absolute(),
        tuple(args.table) if args.table else None,
        mode,
    )
    return fetch.fetch(request)


def _uniques(args: argparse.Namespace) -> None:
    from PyPoE.wiki.poe2.uniques import UniquesParser

    names = UniquesParser(None, args).names
    print("\n".join(matching_names(names, args.query, "unique item")))


def add_snapshot(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--snapshot",
        dest="unique_file",
        metavar="FILE",
        type=Path,
        help="Read a custom JSON snapshot",
    )


def add_data_commands(commands: argparse._SubParsersAction) -> None:
    download = commands.add_parser(
        "download",
        help="Download game files or check a cached build",
        description=f"Give a build number to match your export. PyPoE uses {DEFAULT_BUILD.value} for PoE 2 gems by default.",
        epilog=f"Examples:\n  pypoe data download {DEFAULT_BUILD.value}\n  pypoe data download {DEFAULT_BUILD.value} --table ItemClasses --check",
    )
    download.add_argument(
        "patch",
        nargs="?",
        metavar="BUILD",
        type=PatchVersion.parse,
        help="Dotted build number (required for PoE 1). Omit to fetch the live PoE 2 build.",
    )
    add_game(download)
    download.add_argument(
        "--cache",
        type=Path,
        metavar="DIR",
        help="Cache parent (default: .cache/pypoe2 or .cache/pypoe)",
    )
    download.add_argument(
        "--table", action="append", metavar="NAME", help="Limit to this table (repeatable)"
    )
    mode = download.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help=f"Verify offline (default PoE 2 build: {DEFAULT_BUILD.value})",
    )
    mode.add_argument("--force", action="store_true", help="Download again")
    download.set_defaults(func=_download)

    tables = commands.add_parser(
        "tables",
        help="Search table names offline",
        description="List table names from the bundled schema, one per line.",
        epilog="Examples:\n  pypoe data tables Item\n  pypoe data tables Skill --game 1",
    )
    tables.add_argument(
        "query", metavar="TEXT", nargs="?", help="Filter by a case-insensitive substring"
    )
    tables.add_argument(
        "--patch",
        type=PatchVersion.parse,
        metavar="BUILD",
        help=f"Use the bundled layout for this PoE 2 build (default: {DEFAULT_BUILD.value})",
    )
    add_game(tables)
    add_schema(tables)
    tables.set_defaults(func=list_tables, needs_config=True)

    uniques = commands.add_parser(
        "uniques",
        help="Search unique item names offline",
        description="List names from the PoE 2 snapshot for use with pypoe export unique.",
        epilog="Example:\n  pypoe data uniques hail",
    )
    uniques.add_argument(
        "query", metavar="TEXT", nargs="?", help="Filter by a case-insensitive substring"
    )
    add_snapshot(uniques)
    uniques.set_defaults(func=_uniques)

    schema = commands.add_parser("schema", help="Generate a DAT schema module from JSON")
    add_game(schema)
    import_schema.add_arguments(schema)
    schema.set_defaults(func=import_schema.generate)
