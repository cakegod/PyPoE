"""Commands for acquiring and locating game data, and generating schemas."""

import argparse
from collections.abc import Callable
from pathlib import Path

from PyPoE.cli.arguments import Words
from PyPoE.cli.commands.tables import list_tables
from PyPoE.cli.data_paths import add_data_arguments, parse_patch
from PyPoE.game.schemas.generator import import_schema
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.names import matching_names


def add_game(parser: argparse.ArgumentParser, *, default: int = 2) -> None:
    parser.add_argument(
        "--game", type=int, choices=(1, 2), default=default, help=f"Game (default: {default})"
    )


def _download(args: argparse.Namespace) -> int:
    from PyPoE.game.source import fetch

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
            from PyPoE.support.diagnostics import console

            console(f"Live PoE 2 build {patch.value}. Use --patch {patch.value} for exports.")
    request = fetch.FetchRequest(
        game,
        patch,
        (args.cache or game.cache_root).expanduser().absolute(),
        tuple(args.table) if args.table else None,
        mode,
    )
    return fetch.fetch(request)


def available_names(kind: str, args: argparse.Namespace) -> set[str]:
    if kind == "uniques":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        return UniquesParser(None, args).names

    from PyPoE.wiki.parser_base import get_language
    from PyPoE.wiki.poe2.parser import DataContext

    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    data = DataContext(str(root), get_language(), args.patch)
    if kind == "gems":
        from PyPoE.wiki.poe2.gems.source import gem_names

        return gem_names(data.rr)

    from PyPoE.wiki.poe2.items import item_choices

    return set(item_choices(data.rr, data.language))


def name_search(kind: str, args: argparse.Namespace, label: str) -> Callable[[str], list[str]]:
    """Load once for either a single command or repeated searches in the guide."""
    if kind == "uniques":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        return UniquesParser(None, args).search
    names = available_names(kind, args)
    return lambda query: matching_names(names, query, label)


def _search(args: argparse.Namespace) -> None:
    search = name_search(args.kind, args, args.label)
    print("\n".join(search(args.query)))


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
        type=parse_patch,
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
        type=parse_patch,
        metavar="BUILD",
        help=f"Use the bundled layout for this PoE 2 build (default: {DEFAULT_BUILD.value})",
    )
    add_game(tables)
    tables.set_defaults(func=list_tables)

    for kind, label, export, example in (
        ("uniques", "unique item", "export unique", "hail"),
        ("items", "base item", "export item", "bow"),
        ("gems", "gem", "gem export", "ice"),
    ):
        search = commands.add_parser(
            kind,
            help=f"Search PoE 2 {label} names "
            + ("offline" if kind == "uniques" else "in local game data"),
            description=f"Copy the full name from the results into pypoe {export}. Omit the search to list all names.",
            epilog=f"Example:\n  pypoe data {kind} {example}",
        )
        search.add_argument(
            "query", action=Words, metavar="TEXT", nargs="*", help="Any part of the name"
        )
        if kind == "uniques":
            add_snapshot(search)
        else:
            add_data_arguments(search)
            if kind == "gems":
                search.set_defaults(patch=DEFAULT_BUILD)
        search.set_defaults(func=_search, kind=kind, label=label, needs_config=kind != "uniques")

    schema = commands.add_parser("schema", help="Generate a DAT schema module from JSON")
    add_game(schema)
    import_schema.add_arguments(schema)
    schema.set_defaults(func=import_schema.generate)
