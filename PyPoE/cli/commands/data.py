"""Commands for acquiring and locating game data, and generating schemas."""

import argparse
from collections.abc import Callable
from pathlib import Path

from PyPoE.cli.arguments import CommandParser, UsageError, nonblank, nonblank_path
from PyPoE.cli.commands.tables import list_tables
from PyPoE.cli.data_paths import add_data_arguments, add_read_language, parse_patch, read_language
from PyPoE.cli.resources import NAMES
from PyPoE.game.schemas.generator import import_schema
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_BUILD_POE1, DEFAULT_BUILDS
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.names import checked_local_name, matching_names


def add_game(parser: argparse.ArgumentParser, *, default: int = 2) -> None:
    parser.add_argument(
        "--game", type=int, choices=(1, 2), default=default, help=f"Game (default: {default})"
    )


def add_patch_option(parser) -> None:
    parser.add_argument(
        "--patch",
        type=parse_patch,
        metavar="BUILD",
        help=f"Exact build (default: PoE 2 {DEFAULT_BUILD.value}, PoE 1 {DEFAULT_BUILD_POE1.value})",
    )


def _download(args: argparse.Namespace) -> int:
    from PyPoE.game.source import fetch

    game = fetch.FetchGame(args.game)
    mode = (
        fetch.FetchMode.CHECK
        if args.check
        else fetch.FetchMode.FORCE
        if args.force
        else fetch.FetchMode.REUSE
    )
    if args.latest:
        patch = fetch.latest_build(game)
    else:
        patch = args.patch or DEFAULT_BUILDS[args.game]
    request = fetch.FetchRequest(
        game,
        patch,
        (args.cache or game.cache_root).expanduser().absolute(),
        tuple(args.table) if args.table else None,
        mode,
    )
    return fetch.fetch(request)


def available_names(kind: str, args: argparse.Namespace) -> set[str]:
    from PyPoE.export.context import DataContext
    from PyPoE.game.schemas.errors import SpecificationError
    from PyPoE.game.source.manifest import poe2_build
    from PyPoE.wiki.poe2.items import context_names

    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    data = DataContext(str(root), read_language(args), args.patch)
    try:
        return context_names(kind, data)
    except SpecificationError as exc:
        # Loose, unversioned files default to legacy layouts. Retry the entire
        # search with the current layout so a reader never mixes generations.
        if exc.code != SpecificationError.ERRORS.RUNTIME_ROWSIZE_MISMATCH or poe2_build(
            root, args.patch
        ):
            raise
        return context_names(kind, DataContext(str(root), data.language, DEFAULT_BUILD))


def name_search(kind: str, args: argparse.Namespace) -> Callable[[str], list[str]]:
    """Load once for either a single command or repeated searches in the guide."""
    if kind == "unique":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        return UniquesParser(None, args).search
    names = available_names(kind + "s", args)
    label = NAMES[kind].lower()
    # A line break in a single DAT label must never become two selectable names.
    for name in names:
        checked_local_name(name)
    return lambda query: matching_names(names, query, label)


def _search(args: argparse.Namespace) -> None:
    search = name_search(args.kind, args)
    print("\n".join(search(args.query)))


def add_build(commands: argparse._SubParsersAction) -> None:
    commands.add_parser(
        "build",
        configure=_build,
        help="Download or verify a build cache",
        description="Both actions default to the same pinned build. Only download uses the network.",
        epilog=f"Examples:\n  pypoe build download --patch {DEFAULT_BUILD.value}\n  pypoe build verify --patch {DEFAULT_BUILD.value}",
    )


def _build(resource: CommandParser) -> None:
    actions = resource.commands("action")
    for action, summary in (
        ("download", "Download missing or damaged game files"),
        ("verify", "Check local files without downloading anything"),
    ):
        check = action == "verify"
        task = actions.add_parser(
            action,
            help=summary,
            description=summary,
            epilog=f"Example:\n  pypoe build {action} --patch {DEFAULT_BUILD.value} --table ItemClasses",
        )
        add_game(task)
        build = task if check else task.add_mutually_exclusive_group()
        add_patch_option(build)
        task.add_argument(
            "--cache-dir",
            dest="cache",
            type=nonblank_path,
            metavar="DIR",
            help="Cache parent (default: .cache/pypoe2 or .cache/pypoe)",
        )
        task.add_argument(
            "--table",
            action="append",
            type=nonblank,
            metavar="NAME",
            help="Limit to this table (repeatable)",
        )
        if not check:
            build.add_argument(
                "--latest", action="store_true", help="Look up the live build; fail if unavailable"
            )
            task.add_argument("--force", action="store_true", help="Download again")
        task.set_defaults(func=_download, check=check, force=False, latest=False, live=not check)


def add_snapshot(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--unique-snapshot",
        dest="unique_file",
        type=Path,
        metavar="FILE",
        help="Read this local PoE2DB JSON snapshot instead of the included copy",
    )


def add_find(actions: argparse._SubParsersAction, kind: str) -> argparse.ArgumentParser:
    example = {"table": "Item", "item": "bow", "gem": "ice", "unique": "hail"}[kind]
    source = {
        "table": "the bundled schema",
        "unique": "current names and aliases in the unique item snapshot",
    }.get(kind, "local PoE 2 game data")
    search = actions.add_parser(
        "find",
        help=f"Search {NAMES[kind].lower()} names",
        description=f"Search {source}. Omit the query to list every name. Quote a phrase as one argument.",
        epilog=f"Example:\n  pypoe {kind} find {example}",
    )
    search.add_argument("query", nargs="?", default="", metavar="TEXT", help="Part of a name")
    search.set_defaults(func=_search, kind=kind)
    if kind == "table":
        search.add_argument(
            "--patch",
            type=parse_patch,
            metavar="BUILD",
            help="Choose the bundled layout for this PoE 2 build",
        )
        add_game(search)
        search.set_defaults(func=list_tables)
    elif kind == "unique":
        add_snapshot(search)
    else:
        add_data_arguments(search)
        add_read_language(search)
        search.set_defaults(needs_config=True)
    return search


def add_schema(commands: argparse._SubParsersAction) -> None:
    resource = commands.add_parser(
        "schema",
        help="Generate DAT schema modules from JSON",
        description="Convert a DAT schema to a Python module.",
        epilog="Show options and examples:\n  pypoe schema generate --help",
    )
    task = resource.commands("action").add_parser(
        "generate",
        help="Generate a Python module from a DAT schema",
        description="Read local schema JSON, a URL or the upstream schema. Print Python code or save a new module.",
    )
    add_game(task)
    import_schema.add_arguments(task)
    task.set_defaults(func=_generate)


def _generate(args: argparse.Namespace) -> None:
    if not args.upstream and not args.source:
        raise UsageError("Give a local JSON file, an HTTP(S) URL, or --upstream.")
    import_schema.generate(args)
