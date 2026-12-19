"""Local exports. These commands do not connect to either wiki."""

from __future__ import annotations

import argparse
import re
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Protocol, cast

from PyPoE.cli.arguments import (
    CommandGroup,
    ParserTarget,
    UsageError,
    add_destination,
    add_flag,
    add_output_dir,
    add_text,
    file_or_stdout,
    new_directory,
    nonblank_path,
    page_filename,
    register_argument,
    register_command,
    write_output,
)
from PyPoE.cli.commands.data import add_game, add_snapshot
from PyPoE.cli.data_paths import add_data_arguments, add_read_language
from PyPoE.cli.destinations import Destination
from PyPoE.export.catalog import (
    MAP_KINDS,
    MODULES,
    RESOURCES,
    SELECTORS,
    map_command,
    module_command,
)
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants import poe1 as poe1_constants
from PyPoE.game.constants import poe2 as poe2_constants
from PyPoE.game.source.builds import DEFAULT_BUILD, PatchVersion
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.diagnostics import console, quiet_mode

if TYPE_CHECKING:
    from collections.abc import Generator
    from enum import Enum

    from PyPoE.export.catalog import BuilderCommand
    from PyPoE.export.result import ExporterResult
    from PyPoE.game.formats.identity import Language

# Keep option order, CLI help and the corresponding validation in one place.
_MOD_FILTERS = {
    "domain": ("MOD_DOMAIN", "Mod group, e.g. item or tablet"),
    "generation_type": ("MOD_GENERATION_TYPE", "Type, e.g. prefix or suffix"),
    "game_mode": ("GAME_MODES", "PoE 1 only, e.g. ruthless"),
}
_JSON_OPTIONS = {
    "objects": "Label each value with its column name",
    "compact": "Save space by removing indentation and line breaks",
    "virtual_fields": "Include virtual field headers",
    "record_length": "Include DAT record lengths",
    "ascii": "Escape non-ASCII characters",
}


_POE2 = 2
_HEX_DIGEST_LENGTH = 64


class ExportArgs(Protocol):
    """Typed values produced by argparse for the local export commands."""

    all: bool
    alternate: bool
    ascii: bool
    compact: bool
    data_dir: str | None
    debug: bool
    domain: str | None
    exclude_gems: bool
    fail_fast: bool
    files: list[str] | None
    format: str | None
    game: int
    game_mode: str | None
    gem: list[str] | None
    generation_type: str | None
    id: list[str] | None
    image_format: str | None
    images: Path | None
    item_class: list[str] | None
    item_class_id: list[str] | None
    kind: str
    language: Language | None
    map_kind: str
    map_series: str | None
    map_series_id: str | None
    module: str
    name: list[str]
    objects: bool
    output: Path | None
    output_dir: Path | None
    patch: PatchVersion | None
    query: str
    re_id: str | None
    re_name: str | None
    record_length: bool
    rows: list[int] | None
    target: Path | None
    unique_file: Path | None
    virtual_fields: bool
    wiki_titles: Path | None


def _flag(field: str) -> str:
    return "--" + field.replace("_", "-")


def _name_or_id(
    parser: ParserTarget,
    flag: str,
    dest: str,
    help_text: str,
    *,
    action: str = "store",
) -> None:
    group = parser.add_mutually_exclusive_group()
    for option, field, label in ((flag, dest, "name"), (f"{flag}-id", f"{dest}_id", "ID")):
        register_argument(
            group,
            option,
            dest=field,
            metavar=label.upper(),
            action=action,
            help=help_text.format(label),
        )


def _file_links(parser: ParserTarget) -> None:
    register_argument(
        parser,
        "--no-english-file-links",
        dest="english_file_link",
        action="store_false",
        help="Omit English image links in localized output",
    )


def _output(parser: argparse.ArgumentParser, kind: str) -> None:
    resource = RESOURCES[kind]
    add_destination(parser, directory=True)
    group = parser.add_argument_group("Output")
    if len(resource.formats) > 1:
        register_argument(
            group,
            "--format",
            choices=resource.formats,
            help=f"Output format (default: {resource.formats[0]})",
        )
    if not resource.images:
        return
    add_output_dir(group, "Extract images into a new directory", dest="images", flag="--images-dir")
    register_argument(
        group,
        "--image-format",
        metavar="FORMAT",
        help="Image type or md5sum (default: dds)",
    )


def _pattern(value: str) -> str:
    if not value:
        msg = "give a pattern, or use --all to select every row"
        raise argparse.ArgumentTypeError(msg)
    try:
        pattern = re.compile(value)
    except re.error as exc:
        msg = f"invalid regular expression: {exc}"
        raise argparse.ArgumentTypeError(msg) from exc
    if pattern.pattern != value:
        msg = "pattern was normalized unexpectedly"
        raise argparse.ArgumentTypeError(msg)
    return value


def _enum_name(value: str) -> str:
    if not value.strip():
        msg = "expected a non-blank value"
        raise argparse.ArgumentTypeError(msg)
    return re.sub(r"[\s-]+", "_", value.strip().upper())


def _add_selection(parser: argparse.ArgumentParser, kind: str) -> None:
    register_argument(
        parser,
        "name",
        nargs="*",
        metavar="NAME",
        help="Exact in-game names (quote names with spaces)",
    )
    selectors = parser.add_argument_group("Selection")
    selection = selectors.add_mutually_exclusive_group()
    register_argument(
        selection, "--id", action="append", metavar="ID", help="Exact game ID (repeatable)"
    )
    register_argument(
        selection,
        "--rows",
        type=int,
        nargs=2,
        metavar=("START", "STOP"),
        help="Row range: START included, STOP excluded",
    )
    add_flag(selection, "--all", "Select all rows")
    if kind == "skill":
        register_argument(
            selection,
            "--gem",
            action="append",
            metavar="NAME",
            help="Select a PoE 1 gem by name (repeatable); for PoE 2 use gem export",
        )
    if kind in {"item", "mod", "area", "monster", "passive", "mastery"}:
        register_argument(
            selectors,
            "--filter-id",
            dest="re_id",
            metavar="REGEX",
            type=_pattern,
            help="Filter by game ID (regular expression)",
        )
    if kind == "item":
        add_flag(selectors, "--exclude-gems", "Exclude skill and support gems")
        register_argument(
            selectors,
            "--filter-name",
            dest="re_name",
            metavar="REGEX",
            type=_pattern,
            help="Filter by name (regular expression)",
        )
        _name_or_id(selectors, "--class", "item_class", "Filter by item class {}", action="append")
        _file_links(selectors)
    elif kind == "passive":
        add_flag(
            selectors, "--alternate", "Only alternate passives (PoE 2 --all includes both trees)"
        )
    elif kind == "mod":
        for field, (_, help_text) in _MOD_FILTERS.items():
            register_argument(selectors, _flag(field), type=_enum_name, help=help_text)


def add_export(actions: CommandGroup, kind: str) -> None:
    if kind in SELECTORS:
        resource = SELECTORS[kind]
        help_text = resource.help
        command = actions.add_parser(
            "export",
            help=f"Export {help_text[0].lower() + help_text[1:]}",
            description=f"{help_text}. Choose names or one selection method.",
            epilog=(
                'Examples:\n  pypoe item export "Crude Bow"\n  pypoe item export --filter-name ".*Bow$" --output-dir bows'
                if kind == "item"
                else f"Example:\n  pypoe {kind} export --rows 0 5"
            ),
        )
        _add_selection(command, kind)
        if resource.language:
            add_read_language(command)
        if len(resource.games) == 1:
            command.set_defaults(game=resource.games[0])
        else:
            add_game(command)
        add_data_arguments(command, poe1_only=resource.games == (1,))
        _output(command, kind)
        command.set_defaults(func=_pages, needs_config=True, kind=kind)
    elif kind == "unique":
        command = actions.add_parser(
            "export",
            help="Print or save unique item drafts",
            usage="%(prog)s [OPTIONS] (NAME [NAME ...] | --all)",
            description="Export the included PoE2DB snapshot or a local JSON file. Existing files are never replaced.",
            epilog='Examples:\n  pypoe unique export -o Widowhail.wiki Widowhail\n  pypoe unique export --output-dir drafts "Vow of Naoma" Agnar',
        )
        add_text(command, "name", "NAME", "Exact name or known alias", nargs="*")
        add_flag(command, "--all", "Select every unique in the snapshot")
        _output(command, kind)
        add_snapshot(command)
        command.set_defaults(
            func=_pages,
            kind=kind,
            game=2,
            format="wikitext",
            find_hint="Find names with pypoe unique find TEXT.",
        )
    elif kind == "module":
        register_command(
            actions,
            "export",
            configure=_lua,
            help="Export a named Lua module",
            epilog="Examples:\n  pypoe module export -o tags.lua tags\n  pypoe module export --output-dir keywords keywords",
        )
    elif kind == "map":
        _add_map(actions)
    elif kind == "table":
        _add_table(actions)
        catalog = actions.add_parser(
            "catalog",
            help="Export PoE 2 game tables as wiki Lua",
            description="Save the PoE 2 game table catalog and Lua modules in a new folder.",
            epilog=f"Example:\n  pypoe table catalog --offline --patch {DEFAULT_BUILD.value} --output-dir catalog",
        )
        add_data_arguments(catalog)
        add_output_dir(catalog, "New folder for the catalog and modules", required=True)
        catalog.set_defaults(func=_catalog)
    elif kind == "batch":
        register_command(
            actions,
            "export",
            configure=_batch,
            help="Build a local batch of wiki drafts",
            description="Render wiki pages locally. PoE 1 includes gems. For PoE 2 gems, use gem export --all.",
            epilog="Example:\n  pypoe batch export --output-dir pages",
        )
    else:
        msg = f"No export defined for {kind!r}"
        raise ValueError(msg)


def _add_map(actions: CommandGroup) -> None:
    maps = actions.add_parser(
        "export",
        help="Maps, map series and atlas data (PoE 1)",
        description=(
            "Export PoE 1 map items by name or with --all. Use --kind atlas for atlas nodes "
            "or --kind series for the complete series catalogue."
        ),
        epilog=(
            "Examples:\n  pypoe map export --kind series"
            "\n  pypoe map export --all --series Mirage"
            "\n  pypoe map export --kind atlas --series-id Necropolis"
        ),
    )
    register_argument(maps, "name", nargs="*", metavar="NAME", help="Exact map names")
    add_flag(maps, "--all", "Export every map item")
    register_argument(
        maps,
        "--kind",
        dest="map_kind",
        choices=tuple(MAP_KINDS.values()),
        default="item",
        help="What to export (default: item)",
    )
    _name_or_id(maps, "--series", "map_series", "Select a series by {} (items or atlas only)")
    _file_links(maps)
    _output(maps, "map")
    add_data_arguments(maps, poe1_only=True)
    maps.set_defaults(func=_pages, needs_config=True, kind="map", game=1)


def _add_table(actions: CommandGroup) -> None:
    table = actions.add_parser(
        "export",
        help="Export DAT tables as JSON or Parquet",
        usage="%(prog)s [OPTIONS] (TABLE [TABLE ...] | --all)",
        description="Give one or more table names or use --all. Find names with pypoe table find. JSON prints or uses --output FILE. Parquet requires --output-dir DIR.",
        epilog="Examples:\n  pypoe table export -o items.json ItemClasses\n  pypoe table export --format parquet --output-dir tables ItemClasses",
    )
    register_argument(
        table,
        "files",
        nargs="*",
        metavar="TABLE",
        help="Table names or exact client paths (one path per table)",
    )
    add_flag(
        table,
        "--all",
        "Export all known tables in the build. Missing indexed bundles stop the export.",
    )
    register_argument(
        table,
        "--format",
        choices=RESOURCES["table"].formats,
        default="json",
        help="Output format (default: JSON)",
    )
    add_destination(table, directory=True)
    register_argument(table, "--language", metavar="NAME", help="Override the saved language")
    json_options = table.add_argument_group("JSON only")
    for field, help_text in _JSON_OPTIONS.items():
        add_flag(json_options, _flag(field), help_text)
    add_game(table)
    add_data_arguments(table)
    table.set_defaults(func=_tables, needs_config=True)


def _lua(lua: argparse.ArgumentParser) -> None:
    first, second = set(MODULES[1]), set(MODULES[2])
    register_argument(
        lua,
        "module",
        metavar="MODULE",
        choices=sorted(first | second),
        help="Wiki module to render",
    )
    lua.description = "\n".join(
        f"{label}: {', '.join(sorted(modules))}"
        for label, modules in (
            ("Both games", first & second),
            ("PoE 2", second - first),
            ("PoE 1", first - second),
        )
    )
    _output(lua, "module")
    add_game(lua)
    add_data_arguments(lua)
    add_read_language(lua)
    lua.set_defaults(func=_pages, needs_config=True, kind="module")


def _catalog(args: ExportArgs) -> int:
    from PyPoE.cli.data_paths import gem_source
    from PyPoE.export.context import DataContext
    from PyPoE.game.formats.identity import Language
    from PyPoE.game.source.manifest import pinned_index_sha256
    from PyPoE.wiki.poe2.catalog_builder import build_catalog

    if args.output_dir is None:
        msg = "Choose --output-dir DIR for the catalog."
        raise UsageError(msg)
    Destination(args.output_dir).before_work()
    root, patch = gem_source(args)
    if len(pinned_index_sha256(root, patch)) != _HEX_DIGEST_LENGTH:
        msg = "Unexpected index digest length."
        raise ValueError(msg)
    with new_directory(args.output_dir) as folder:
        catalog, _ = build_catalog(DataContext(str(root), Language("English"), patch), folder)
    console(f"Saved {len(catalog.tables):,} tables to {args.output_dir}")
    if catalog.unindexed:
        console(
            f"Check tables.json for ambiguous or missing keys in {len(catalog.unindexed)} tables."
        )
    if catalog.failures or not catalog.tables:
        console(f"Check {args.output_dir / 'tables.json'} for unreadable or missing tables.")
        return 1
    return 0


def _batch(parser: argparse.ArgumentParser) -> None:
    add_game(parser)
    add_data_arguments(parser)
    register_argument(
        parser,
        "--wiki-titles",
        type=nonblank_path,
        help="JSON title snapshot for new/existing counts",
    )
    add_flag(parser, "--fail-fast", "Stop at the first builder or render failure")
    add_output_dir(parser, "Write pages and a manifest here (default: summary only)")
    parser.set_defaults(func=run_batch, needs_config=True)


def run_batch(args: ExportArgs) -> int:
    from PyPoE.export.batch import Batch
    from PyPoE.export.jobs import release_jobs

    return Batch(tuple(release_jobs(game=args.game))).run(
        game=args.game,
        data_dir=args.data_dir,
        patch=args.patch,
        title_snapshot=args.wiki_titles,
        directory=args.output_dir,
        fail_fast=args.fail_fast,
        debug=args.debug,
    )


def _tables(args: ExportArgs) -> int:
    from PyPoE.cli.commands.tables import export_json, export_parquet

    if args.all == bool(args.files):
        msg = "Give one or more table names, or use --all"
        raise UsageError(msg)
    args.files = None if args.all else args.files
    if args.format == "parquet":
        if args.output_dir is None:
            msg = "Parquet needs a new directory: --output-dir DIR"
            raise UsageError(msg)
        if any(getattr(args, field) for field in _JSON_OPTIONS):
            msg = "JSON output options cannot be used with Parquet"
            raise UsageError(msg)
        args.target = args.output_dir
        return export_parquet(args)
    if args.output_dir is not None:
        msg = "JSON produces one document. Use --output FILE or omit it for stdout."
        raise UsageError(msg)
    args.target = file_or_stdout(args.output)
    return export_json(args)


def _selection(args: ExportArgs) -> str:
    gem = getattr(args, "gem", None)
    if args.name and (args.id or args.rows or args.all or gem):
        msg = "Use names or a selection flag, not both"
        raise UsageError(msg)
    if args.rows and not 0 <= args.rows[0] < args.rows[1]:
        msg = "--rows needs 0 <= START < STOP"
        raise UsageError(msg)
    filter_id = getattr(args, "re_id", None)
    by_filter = any(
        getattr(args, key, None)
        for key in ("re_name", "item_class", "item_class_id", *_MOD_FILTERS)
    ) or (filter_id and args.kind not in {"passive", "mastery"})
    if args.all and (by_filter or filter_id):
        msg = "Filters select matching records directly; remove --all"
        raise UsageError(msg)
    if by_filter and (args.name or args.id or args.rows):
        msg = "These filters cannot be combined with names, --id or --rows"
        raise UsageError(msg)
    if by_filter:
        return "by_filter"
    if gem:
        return "by_gem"
    if args.id:
        return "by_id"
    if args.name:
        return "by_name"
    if args.rows or args.all or filter_id:
        return "by_rowid"
    msg = "Give a name or choose a selection such as --id, --rows or --all"
    raise UsageError(msg)


def _command(args: ExportArgs) -> BuilderCommand:
    kind, game = args.kind, args.game
    if (kind == "unique" or (kind == "map" and args.map_kind == "item")) and (
        bool(args.name) == args.all
    ):
        msg = f"Give one or more {kind} names, or use --all"
        raise UsageError(msg)
    if kind == "unique":
        return RESOURCES[kind].command(game, "all")
    if game == _POE2 and kind == "skill" and args.gem:
        msg = "For PoE 2 gems, use 'pypoe gem export NAME' instead"
        raise UsageError(msg)
    if kind == "module":
        if args.module not in MODULES[game]:
            msg = f"Lua module {args.module!r} is only available with --game {3 - game}."
            raise UsageError(msg)
        return module_command(game, args.module)
    if kind == "map":
        if args.map_kind != "item":
            if args.format:
                msg = "--format only applies to map items"
                raise UsageError(msg)
            if args.name or args.all:
                msg = "Map names and --all are only accepted when exporting map items"
                raise UsageError(msg)
        if args.map_kind == "series" and (
            args.map_series is not None or args.map_series_id is not None
        ):
            msg = (
                "--kind series exports the complete catalogue. "
                "Use --series or --series-id with map items or --kind atlas."
            )
            raise UsageError(msg)
        return map_command(args.map_kind)
    action = _selection(args)
    if kind == "mod":
        limits = poe1_constants if game == 1 else poe2_constants
        for field, value, allowed in (
            ("domain", args.domain, limits.MOD_DOMAIN),
            ("generation_type", args.generation_type, limits.MOD_GENERATION_TYPE),
            ("game_mode", args.game_mode, poe1_constants.GAME_MODES if game == 1 else None),
        ):
            if value:
                if allowed is None:
                    msg = f"{_flag(field)} is not available for PoE {game}"
                    raise UsageError(msg)
                enum_type: type[Enum] = allowed
                if value not in enum_type.__members__:
                    msg = f"Invalid {_flag(field)}: {value!r}. Choose from {', '.join(enum_type.__members__)}"
                    raise UsageError(msg)
    return RESOURCES[kind].command(game, action, alternate=getattr(args, "alternate", False))


def _protect_snapshots(target: Path | None, snapshots: set[Path]) -> None:
    if target is None:
        return
    for snapshot in snapshots:
        if target.resolve() == snapshot or (
            target.exists() and snapshot.exists() and target.samefile(snapshot)
        ):
            msg = "Choose an output file separate from the unique snapshot."
            raise ValueError(msg)


@contextmanager
def _image_workspace(directory: Path | None, target: Path | None) -> Generator[str]:
    """The builders write to workspace/img. Publish completed artwork to DIR.

    Yields:
        The computed value.

    Raises:
        OSError: Raised when the operation cannot complete.
        UsageError: Raised when the operation cannot complete.
    """
    if directory is None:
        yield "."
        return
    if target is not None:
        images, pages = directory.resolve(), target.resolve()
        if images.is_relative_to(pages) or pages.is_relative_to(images):
            msg = "Choose a separate --images-dir for artwork."
            raise UsageError(msg)
    images = Destination(directory, kind="--images-dir")
    # Artwork affects rendering and needs its workspace before semantic checks.
    images.before_work()
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pypoe-images-", dir=directory.parent) as temp:
        completed = False
        try:
            yield temp
            completed = True
        finally:
            if completed:
                staged = Path(temp, "img")
                if staged.is_dir():
                    images.check()
                    renamed = staged.rename(directory)
                    if renamed != directory:
                        msg = "Could not move staged artwork."
                        raise OSError(msg)
                    console(f"Saved artwork in {directory}")


def _options(args: ExportArgs, image_dir: Path | None) -> BuilderOptions:
    image_format = cast("str | None", getattr(args, "image_format", None))
    if image_format and not image_dir:
        msg = "--image-format requires --images-dir DIR"
        raise UsageError(msg)
    if image_format and not re.fullmatch(r"[A-Za-z0-9]+", image_format):
        msg = "Use an image format such as png, dds or md5sum"
        raise UsageError(msg)
    data_dir = getattr(args, "data_dir", None)
    if args.kind != "unique":
        root = resolve_data_root(poe2=args.game == _POE2, data_dir=data_dir, patch=args.patch)
        data_dir = str(root)
    rows = cast("list[int] | None", getattr(args, "rows", None))
    start = rows[0] if rows else 0
    end = rows[1] if rows and len(rows) > 1 else None
    convert_images = None
    if image_format and image_format != "dds":
        convert_images = "md5sum" if image_format == "md5sum" else "." + image_format
    format_name = getattr(args, "format", None)
    item_scope = (
        "items"
        if args.kind == "item" and (args.game == _POE2 or getattr(args, "exclude_gems", False))
        else None
    )
    gem = getattr(args, "gem", None)
    names = gem or getattr(args, "name", None)
    raw_hint = getattr(args, "find_hint", None)
    find_hint = raw_hint if isinstance(raw_hint, str) else "Check the name in your unique snapshot."
    return BuilderOptions(
        game=args.game,
        patch=getattr(args, "patch", None),
        language=getattr(args, "language", None),
        data_dir=data_dir,
        unique_file=getattr(args, "unique_file", None),
        find_hint=find_hint,
        debug=getattr(args, "debug", False),
        name=tuple(names or ()),
        id=tuple(getattr(args, "id", None) or ()),
        start=start,
        end=end,
        re_id=getattr(args, "re_id", None),
        re_name=getattr(args, "re_name", None),
        item_class=tuple(getattr(args, "item_class", None) or ()),
        item_class_id=tuple(getattr(args, "item_class_id", None) or ()),
        map_series=getattr(args, "map_series", None),
        map_series_id=getattr(args, "map_series_id", None),
        domain=getattr(args, "domain", None),
        generation_type=getattr(args, "generation_type", None),
        game_mode=getattr(args, "game_mode", None),
        format="module" if format_name == "lua" else "template",
        store_images=image_dir is not None,
        convert_images=convert_images,
        english_file_link=getattr(args, "english_file_link", True),
        item_scope=item_scope,
    )


def _split_files(pages: ExporterResult, *, lua: bool) -> dict[str, tuple[str, str]]:
    """Resolve every filename and collision before publishing pages or images.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    files: dict[str, tuple[str, str]] = {}
    for index, page in enumerate(pages, 1):
        name = page_filename(page.out_file, f"page-{index}.wiki")
        if lua:
            name = name.removesuffix(".wiki").removesuffix(".txt") + ".lua"
        if page.hold:
            path = Path(name)
            name = f"{path.stem} - review{path.suffix}"
        key = name.casefold()
        if key in files:
            msg = f"Multiple pages map to {name!r}. Export them separately."
            raise ValueError(msg)
        files[key] = (name, page.text)
    return files


def _pages(args: ExportArgs) -> int:
    from PyPoE.export.jobs import check_pages, page_text, select_pages

    output_dir = args.output_dir
    split = output_dir is not None
    target = output_dir if split else file_or_stdout(args.output)
    command = _command(args)
    if args.kind == "unique":
        from PyPoE.wiki.poe2.uniques import DATA_FILE

        snapshots = {DATA_FILE.resolve()}
        if args.unique_file is not None:
            snapshots.add(args.unique_file.expanduser().resolve())
        _protect_snapshots(target, snapshots)
    image_dir = getattr(args, "images", None)
    options = _options(args, image_dir)
    lua_records = options.format == "module"
    destination = Destination(target)
    with _image_workspace(image_dir, target) as workspace, destination.after_validation():
        source = command.open(workspace, options)
        summarize = (
            split
            and args.game == _POE2
            and args.kind in {"item", "mod", "passive"}
            and args.all
            and not args.debug
        )
        with quiet_mode() if summarize else nullcontext():
            pages = select_pages(command, source, options, args.kind)
            if args.kind == "passive" and args.game == _POE2 and args.all and not args.alternate:
                # The release topic covers both tables. Reuse its data and translation caches.
                alternate = RESOURCES["passive"].command(2, "by_rowid", alternate=True)
                extra = alternate.build(
                    alternate.open(workspace, options, source.data_context), options
                )
                pages.extend(extra)
                pages.skipped.extend(extra.skipped)
                pages.failures.extend(extra.failures)
        held = check_pages(pages, options)
        if (lua_records or args.kind == "module") and len(pages) > 1 and not split:
            msg = "This export produces multiple Lua modules. Use --output-dir DIR."
            raise ValueError(msg)
        files = _split_files(pages, lua=lua_records) if split else {}
    if output_dir is None:
        write_output(page_text(pages), target, overwrite=False)
    else:
        with new_directory(output_dir) as folder:
            for name, text in files.values():
                with (folder / name).open("x", encoding="utf-8") as stream:
                    written = stream.write(text)
                    if written != len(text):
                        msg = f"Short write for {name}"
                        raise OSError(msg)
        console(
            f"Saved {len(files):,} {'file' if len(files) == 1 else 'files'} in {args.output_dir}"
        )
        if held:
            console(f"Check the {held:,} files marked 'review' for incomplete data.")
    return int(bool(pages.failures))
