"""Commands for acquiring and locating game data, and generating schemas."""

import argparse
import sys
from typing import Protocol, cast
lazy from collections.abc import Callable
lazy from pathlib import Path

from pypoe.cli.arguments import (
    CommandGroup,
    CommandParser,
    ParserTarget,
    UsageError,
    add_file,
    add_flag,
    add_text,
    nonblank_path,
    register_argument,
    register_command,
)
from pypoe.cli.commands.tables import list_tables
from pypoe.cli.data_paths import add_data_arguments, add_read_language, parse_patch, read_language
from pypoe.export.options import BuilderOptions
from pypoe.export.resources import NAMES
from pypoe.game.schemas.generator import import_schema
from pypoe.game.source.builds import DEFAULT_BUILD, DEFAULT_BUILD_POE1, DEFAULT_BUILDS, PatchVersion
from pypoe.game.source.discovery import resolve_data_root
from pypoe.support.names import checked_local_name, matching_names
lazy from pypoe.game.formats.identity import Language

_POE2 = 2


def add_game(parser: argparse.ArgumentParser, *, default: int = 2) -> None:
    register_argument(
        parser,
        "--game",
        type=int,
        choices=(1, 2),
        default=default,
        help=f"Game (default: {default})",
    )


class DownloadArgs(Protocol):
    cache: Path | None
    check: bool
    force: bool
    game: int
    latest: bool
    patch: PatchVersion | None
    table: list[str] | None


class NameSearchArgs(Protocol):
    data_dir: str | None
    language: Language | None
    patch: PatchVersion | None


class SearchArgs(NameSearchArgs, Protocol):
    kind: str
    query: str | None


class GenerateArgs(Protocol):
    game: int
    output: str
    source: str | None
    upstream: bool


def add_patch_option(parser: ParserTarget) -> None:
    register_argument(
        parser,
        "--patch",
        type=parse_patch,
        metavar="BUILD",
        help=f"Exact build (default: PoE 2 {DEFAULT_BUILD.value}, PoE 1 {DEFAULT_BUILD_POE1.value})",
    )


def _download(args: DownloadArgs) -> int:
    from pypoe.game.source import fetch

    game = fetch.FetchGame(args.game)
    mode = (
        fetch.FetchMode.CHECK
        if args.check
        else fetch.FetchMode.FORCE
        if args.force
        else fetch.FetchMode.REUSE
    )
    patch = fetch.latest_build(game) if args.latest else args.patch or DEFAULT_BUILDS[args.game]
    request = fetch.FetchRequest(
        game,
        patch,
        (args.cache or game.cache_root).expanduser().absolute(),
        tuple(args.table) if bool(args.table) else None,
        mode,
    )
    result = fetch.fetch(request)
    if not bool(result) and args.game == _POE2 and not bool(args.table) and not args.check:
        from pypoe.wiki.release.client_index import prepare_client

        try:
            prepare_client(request.cache, patch)
        except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
            print(f"Build index skipped: {exc}", file=sys.stderr)
    return result


def available_names(kind: str, args: NameSearchArgs) -> set[str]:
    from pypoe.export.context import DataContext
    from pypoe.game.schemas.errors import SpecificationError
    from pypoe.game.source.manifest import poe2_build
    from pypoe.wiki.poe2.items import context_names

    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    data = DataContext(str(root), read_language(args), args.patch)
    try:
        return context_names(kind, data)
    except SpecificationError as exc:
        # Loose, unversioned files default to legacy layouts. Retry the entire
        # search with the current layout so a reader never mixes generations.
        if bool(
            exc.code != SpecificationError.ERRORS.RUNTIME_ROWSIZE_MISMATCH
            or poe2_build(root, args.patch)
        ):
            raise
        return context_names(kind, DataContext(str(root), data.language, DEFAULT_BUILD))


def name_search(kind: str, args: NameSearchArgs) -> Callable[[str], list[str]]:
    """Load once for either a single command or repeated searches in the guide.

    Returns:
        The computed value.
    """
    if kind == "unique":
        from pypoe.wiki.poe2.uniques import UniquesParser

        unique_file = cast("Path | None", getattr(args, "unique_file", None))
        return UniquesParser(None, BuilderOptions(unique_file=unique_file)).search
    names = available_names(kind + "s", args)
    label = NAMES[kind].lower()
    # A line break in a single DAT label must never become two selectable names.
    checked = [checked_local_name(name) for name in names]
    return lambda query: matching_names(checked, query, label)


def _search(args: SearchArgs) -> None:
    search = name_search(args.kind, args)
    print("\n".join(search(args.query or "")))


def add_build(commands: CommandGroup) -> None:
    register_command(
        commands,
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
        register_argument(
            task,
            "--cache-dir",
            dest="cache",
            type=nonblank_path,
            metavar="DIR",
            help="Cache parent (default: .cache/pypoe2 or .cache/pypoe)",
        )
        add_text(task, "--table", "NAME", "Limit to this table (repeatable)", action="append")
        if not check:
            add_flag(build, "--latest", "Look up the live build; fail if unavailable")
            add_flag(task, "--force", "Download again")
        task.set_defaults(func=_download, check=check, force=False, latest=False, live=not check)


def add_snapshot(parser: argparse.ArgumentParser) -> None:
    add_file(
        parser,
        "--unique-snapshot",
        "Read this local PoE2DB JSON snapshot instead of the included copy",
        dest="unique_file",
    )


def add_find(actions: CommandGroup, kind: str) -> None:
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
    register_argument(search, "query", nargs="?", default="", metavar="TEXT", help="Part of a name")
    search.set_defaults(func=_search, kind=kind)
    if kind == "table":
        register_argument(
            search,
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


def add_schema(commands: CommandGroup) -> None:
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


def _generate(args: GenerateArgs) -> None:
    if not args.upstream and not bool(args.source):
        raise UsageError("Give a local JSON file, an HTTP(S) URL, or --upstream.")
    import_schema.generate(
        argparse.Namespace(
            source=args.source,
            upstream=args.upstream,
            output=args.output,
            game=args.game,
        )
    )
