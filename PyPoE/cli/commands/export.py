"""Local exports. These commands do not connect to either wiki."""

from __future__ import annotations

import argparse
import re
from collections.abc import Generator, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from PyPoE.cli.arguments import (
    UsageError,
    add_destination,
    file_or_stdout,
    new_directory,
    output_directory,
    page_filename,
    require_new,
    write_output,
)
from PyPoE.cli.commands.data import add_game
from PyPoE.cli.data_paths import add_data_arguments, add_read_language
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.diagnostics import Msg, console, quiet_mode, review, single_line

if TYPE_CHECKING:
    from PyPoE.wiki.poe2.batch_jobs import BuilderCommand
    from PyPoE.wiki.poe2.page_results import PageResult

# The positional terms are always exact in-game names. Other selectors get
# explicit flags, so a name that happens to look like a row number isn't ambiguous.
# Each entry provides the CLI help and the lazily imported module and parser.
SELECTORS = {
    "item": ("Base items", "items", "ItemsParser"),
    "skill": ("Skills and granted effects", "skills", "SkillParser"),
    "mod": ("Modifiers", "mods", "ModParser"),
    "passive": ("Passive skills", "passives", "PassiveSkillParser"),
    "area": ("Areas", "areas", "AreaParser"),
    "monster": ("Monsters", "monsters", "MonsterParser"),
    "ascendancy": ("Ascendancies (PoE 2)", "ascendancies", "AscendancyParser"),
    "mastery": ("Passive masteries (PoE 1)", "masteries", "MasteryParser"),
    "incursion": ("Incursion rooms (PoE 1)", "incursion", "IncursionRoomParser"),
}
LUA_POE1 = {
    "ot": "OTStatsParser",
    "minimap": "MinimapIconsParser",
    "monster": "MonsterParser",
    "packs": "MonsterPackParser",
    "bestiary": "BestiaryParser",
    "blight": "BlightParser",
    "crafting-bench": "CraftingBenchParser",
    "delve": "DelveParser",
    "harvest": "HarvestParser",
    "heist": "HeistParser",
    "pantheon": "PantheonParser",
    "synthesis": "SynthesisParser",
    "mercenaries": "MercenariesParser",
}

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


def _flag(field: str) -> str:
    return "--" + field.replace("_", "-")


def _name_or_id(
    parser: argparse._ActionsContainer,
    flag: str,
    dest: str,
    help_text: str,
    *,
    action: str = "store",
) -> None:
    group = parser.add_mutually_exclusive_group()
    for option, field, label in ((flag, dest, "name"), (f"{flag}-id", f"{dest}_id", "ID")):
        group.add_argument(
            option,
            dest=field,
            metavar=label.upper(),
            action=action,
            help=help_text.format(label),
        )


def _file_links(parser: argparse._ActionsContainer) -> None:
    parser.add_argument(
        "--no-english-file-links",
        dest="english_file_link",
        action="store_false",
        help="Omit English image links in localized output",
    )


def _output(parser: argparse.ArgumentParser, *, images: bool = True, lua: bool = False) -> None:
    add_destination(parser, directory=True)
    group = parser.add_argument_group("Output")
    if not lua:
        group.add_argument(
            "--format", choices=("wikitext", "lua"), help="Output format (default: wikitext)"
        )
    if not images:
        return
    group.add_argument(
        "--images-dir",
        dest="images",
        type=output_directory,
        metavar="DIR",
        help="Extract images into a new directory",
    )
    group.add_argument(
        "--image-format",
        metavar="FORMAT",
        help="Image type or md5sum (default: dds)",
    )


def _pattern(value: str) -> str:
    if not value:
        raise argparse.ArgumentTypeError("give a pattern, or use --all to select every row")
    try:
        re.compile(value)
    except re.error as exc:
        raise argparse.ArgumentTypeError(f"invalid regular expression: {exc}") from exc
    return value


def _enum_name(value: str) -> str:
    return re.sub(r"[\s-]+", "_", value.strip().upper())


def _add_selection(parser: argparse.ArgumentParser, kind: str) -> None:
    parser.add_argument(
        "name", nargs="*", metavar="NAME", help="Exact in-game names (quote names with spaces)"
    )
    selectors = parser.add_argument_group("Selection")
    selection = selectors.add_mutually_exclusive_group()
    selection.add_argument("--id", action="append", metavar="ID", help="Exact game ID (repeatable)")
    selection.add_argument(
        "--rows",
        type=int,
        nargs=2,
        metavar=("START", "STOP"),
        help="Row range: START included, STOP excluded",
    )
    selection.add_argument("--all", action="store_true", help="Select all rows")
    if kind == "skill":
        selection.add_argument(
            "--gem",
            action="append",
            metavar="NAME",
            help="Select a PoE 1 gem by name (repeatable); for PoE 2 use gem export",
        )
    if kind in {"item", "mod", "area", "monster", "passive", "mastery"}:
        selectors.add_argument(
            "--filter-id",
            dest="re_id",
            metavar="REGEX",
            type=_pattern,
            help="Filter by game ID (regular expression)",
        )
    if kind == "item":
        selectors.add_argument(
            "--exclude-gems", action="store_true", help="Exclude skill and support gems"
        )
        selectors.add_argument(
            "--filter-name",
            dest="re_name",
            metavar="REGEX",
            type=_pattern,
            help="Filter by name (regular expression)",
        )
        _name_or_id(selectors, "--class", "item_class", "Filter by item class {}", action="append")
        _file_links(selectors)
    elif kind == "passive":
        selectors.add_argument(
            "--alternate",
            action="store_true",
            help="Only alternate passives (PoE 2 --all includes both trees)",
        )
    elif kind == "mod":
        for field, (_, help_text) in _MOD_FILTERS.items():
            selectors.add_argument(_flag(field), type=_enum_name, help=help_text)


def add_export(actions: argparse._SubParsersAction, kind: str) -> None:
    if kind in SELECTORS:
        help_text, _, _ = SELECTORS[kind]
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
        if kind in {"item", "mod", "passive", "area", "ascendancy"}:
            add_read_language(command)
        if kind in {"mastery", "incursion", "ascendancy"}:
            command.set_defaults(game=2 if kind == "ascendancy" else 1)
        else:
            add_game(command)
        add_data_arguments(command, poe1_only=kind in {"mastery", "incursion"})
        _output(command, images=kind not in {"mod", "area", "monster"})
        command.set_defaults(func=_pages, needs_config=True, kind=kind)
    elif kind == "module":
        actions.add_parser(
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
        catalog.add_argument(
            "--output-dir",
            type=output_directory,
            required=True,
            metavar="DIR",
            help="New folder for the catalog and modules",
        )
        catalog.set_defaults(func=_catalog)
    elif kind == "batch":
        actions.add_parser(
            "export",
            configure=_batch,
            help="Run the PoE 2 release export suite offline",
            description="Render PoE 2 wiki pages locally without publishing.",
            epilog="Example:\n  pypoe batch export --output-dir pages",
        )
    else:
        raise ValueError(f"No export defined for {kind!r}")


def _add_map(actions: argparse._SubParsersAction) -> None:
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
    maps.add_argument("name", nargs="*", metavar="NAME", help="Exact map names")
    maps.add_argument("--all", action="store_true", help="Export every map item")
    maps.add_argument(
        "--kind",
        dest="map_kind",
        choices=("item", "series", "atlas"),
        default="item",
        help="What to export (default: item)",
    )
    _name_or_id(maps, "--series", "map_series", "Select a series by {} (items or atlas only)")
    _file_links(maps)
    _output(maps)
    add_data_arguments(maps, poe1_only=True)
    maps.set_defaults(func=_pages, needs_config=True, kind="map", game=1)


def _add_table(actions: argparse._SubParsersAction) -> None:
    table = actions.add_parser(
        "export",
        help="Export DAT tables as JSON or Parquet",
        usage="%(prog)s [OPTIONS] (TABLE [TABLE ...] | --all)",
        description="Give one or more table names or use --all. Find names with pypoe table find. JSON prints or uses --output FILE. Parquet requires --output-dir DIR.",
        epilog="Examples:\n  pypoe table export -o items.json ItemClasses\n  pypoe table export --format parquet --output-dir tables ItemClasses",
    )
    table.add_argument(
        "files",
        nargs="*",
        metavar="TABLE",
        help="Table names or exact client paths (one path per table)",
    )
    table.add_argument(
        "--all",
        action="store_true",
        help="Export all known tables in the build. Missing indexed bundles stop the export.",
    )
    table.add_argument(
        "--format",
        choices=("json", "parquet"),
        default="json",
        help="Output format (default: JSON)",
    )
    add_destination(table, directory=True)
    table.add_argument("--language", metavar="NAME", help="Override the saved language")
    json_options = table.add_argument_group("JSON only")
    for field, help_text in _JSON_OPTIONS.items():
        json_options.add_argument(_flag(field), action="store_true", help=help_text)
    add_game(table)
    add_data_arguments(table)
    table.set_defaults(func=_tables, needs_config=True)


def _lua(lua: argparse.ArgumentParser) -> None:
    from PyPoE.wiki.poe2.lua import MODULES

    lua.add_argument(
        "module",
        metavar="MODULE",
        choices=sorted(LUA_POE1.keys() | MODULES.keys()),
        help="Wiki module to render",
    )
    lua.description = "\n".join(
        f"{label}: {', '.join(sorted(modules))}"
        for label, modules in (
            ("Both games", LUA_POE1.keys() & MODULES.keys()),
            ("PoE 2", MODULES.keys() - LUA_POE1.keys()),
            ("PoE 1", LUA_POE1.keys() - MODULES.keys()),
        )
    )
    _output(lua, lua=True)
    add_game(lua)
    add_data_arguments(lua)
    add_read_language(lua)
    lua.set_defaults(func=_pages, needs_config=True, kind="lua")


def _catalog(args: argparse.Namespace) -> int:
    from PyPoE.cli.catalog_builder import build_catalog
    from PyPoE.cli.data_paths import gem_source
    from PyPoE.game.formats.identity import Language
    from PyPoE.game.source.manifest import pinned_index_sha256
    from PyPoE.wiki.poe2.parser import DataContext

    if args.output_dir.exists() or args.output_dir.is_symlink():
        raise ValueError(f"{args.output_dir} already exists. Choose a new destination.")
    root, patch = gem_source(args)
    pinned_index_sha256(root, patch)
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
    add_data_arguments(parser)
    parser.add_argument(
        "--wiki-titles", type=Path, help="JSON title snapshot for new/existing counts"
    )
    parser.add_argument(
        "--fail-fast", action="store_true", help="Stop at the first builder or render failure"
    )
    parser.add_argument(
        "--output-dir",
        metavar="DIR",
        type=output_directory,
        help="Write pages and a manifest here (default: summary only)",
    )
    parser.set_defaults(func=run_batch, needs_config=True)


def run_batch(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.batch import AllCommandHandler
    from PyPoE.wiki.poe2.builders import release_jobs

    return AllCommandHandler(release_jobs()).run(args)


def _tables(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.tables import export_json, export_parquet

    if args.all == bool(args.files):
        raise UsageError("Give one or more table names, or use --all")
    args.files = None if args.all else args.files
    if args.format == "parquet":
        if args.output_dir is None:
            raise UsageError("Parquet needs a new directory: --output-dir DIR")
        if any(getattr(args, field) for field in _JSON_OPTIONS):
            raise UsageError("JSON output options cannot be used with Parquet")
        args.target = args.output_dir
        return export_parquet(args)
    if args.output_dir is not None:
        raise UsageError("JSON produces one document. Use --output FILE or omit it for stdout.")
    args.target = file_or_stdout(args.output)
    return export_json(args)


def _selection(args: argparse.Namespace) -> str:
    gem = getattr(args, "gem", None)
    if args.name and (args.id or args.rows or args.all or gem):
        raise UsageError("Use names or a selection flag, not both")
    args.start, args.end = args.rows or (0, None)
    if args.rows and not 0 <= args.start < args.end:
        raise UsageError("--rows needs 0 <= START < STOP")
    filter_id = getattr(args, "re_id", None)
    by_filter = any(
        getattr(args, key, None)
        for key in ("re_name", "item_class", "item_class_id", *_MOD_FILTERS)
    ) or (filter_id and args.kind not in {"passive", "mastery"})
    if args.all and (by_filter or filter_id):
        raise UsageError("Filters select matching records directly; remove --all")
    if by_filter and (args.name or args.id or args.rows):
        raise UsageError("These filters cannot be combined with names, --id or --rows")
    if by_filter:
        return "by_filter"
    if gem:
        args.name = gem
        return "by_gem"
    if args.id:
        return "by_id"
    if args.name:
        return "by_name"
    if args.rows or args.all or filter_id:
        return "by_rowid"
    raise UsageError("Give a name or choose a selection such as --id, --rows or --all")


def _command(args: argparse.Namespace) -> BuilderCommand:
    from importlib import import_module

    from PyPoE.wiki.poe2.batch_jobs import BuilderCommand

    kind, game = args.kind, args.game
    if kind == "unique" or (kind == "map" and args.map_kind == "item"):
        if bool(args.name) == args.all:
            raise UsageError(f"Give one or more {kind} names, or use --all")
    if kind == "unique":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        return BuilderCommand(UniquesParser, UniquesParser.all)
    if game == 2 and kind == "skill" and args.gem:
        raise UsageError("For PoE 2 gems, use 'pypoe gem export NAME' instead")
    if kind == "lua":
        from PyPoE.wiki.poe2.lua import MODULES

        modules = LUA_POE1 if game == 1 else MODULES
        if args.module not in modules:
            other = 1 if game == 2 else 2
            raise UsageError(f"Lua module {args.module!r} is only available with --game {other}.")
        if game == 2:
            builder = MODULES[args.module]
            return BuilderCommand(builder, builder.main)
        module, cls, action = "lua", LUA_POE1[args.module], "main"
    elif kind == "map":
        if args.map_kind != "item":
            if args.format:
                raise UsageError("--format only applies to map items")
            if args.name or args.all:
                raise UsageError("Map names and --all are only accepted when exporting map items")
        if args.map_kind == "series" and (
            args.map_series is not None or args.map_series_id is not None
        ):
            raise UsageError(
                "--kind series exports the complete catalogue. "
                "Use --series or --series-id with map items or --kind atlas."
            )
        module, cls = "maps", "MapsParser"
        action = {
            "item": "export_maps",
            "series": "export_map_series",
            "atlas": "export_atlas_nodes",
        }[args.map_kind]
    else:
        _, module, cls = SELECTORS[kind]
        if kind == "passive" and getattr(args, "alternate", False):
            cls = "AlternatePassiveSkillParser"
        action = _selection(args)
    if kind == "mod":
        limits = import_module(f"PyPoE.game.constants.poe{game}")
        for field, (enum, _) in _MOD_FILTERS.items():
            if value := getattr(args, field):
                allowed = getattr(limits, enum, None) if game == 1 or field != "game_mode" else None
                if allowed is None:
                    raise UsageError(f"{_flag(field)} is not available for PoE {game}")
                if value not in allowed.__members__:
                    raise UsageError(
                        f"Invalid {_flag(field)}: {value!r}. Choose from {', '.join(allowed.__members__)}"
                    )
    cls = getattr(import_module(f"PyPoE.wiki.poe{game}.{module}"), cls)
    return BuilderCommand(cls, getattr(cls, action))


def _render(pages: list[PageResult] | list[dict]) -> Iterator[tuple[str | None, str, str]]:
    from PyPoE.wiki.poe2.page_results import PageResult

    for page in pages:
        if isinstance(page, PageResult):
            yield page.out_file, page.render(), page.hold
        else:
            text = page["text"]
            yield page["out_file"], text() if callable(text) else text, ""


def _protect_snapshots(target: Path | None, snapshots: set[Path]) -> None:
    if target is None:
        return
    for snapshot in snapshots:
        if target.resolve() == snapshot or (
            target.exists() and snapshot.exists() and target.samefile(snapshot)
        ):
            raise ValueError("Choose an output file separate from the unique snapshot.")


@contextmanager
def _image_workspace(directory: Path | None, target: Path | None) -> Generator[str]:
    """The builders write to workspace/img. Publish completed artwork to DIR."""
    if directory is None:
        yield "."
        return
    if target is not None:
        images, pages = directory.resolve(), target.resolve()
        if images.is_relative_to(pages) or pages.is_relative_to(images):
            raise UsageError("Choose a separate --images-dir for artwork.")
        require_new(target)
    require_new(directory, "--images-dir")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pypoe-images-", dir=directory.parent) as temp:
        yield temp
        staged = Path(temp, "img")
        if staged.is_dir():
            require_new(directory, "--images-dir")
            staged.rename(directory)
            console(f"Saved artwork in {directory}")


def require_pages(pages, args: argparse.Namespace) -> None:
    if not pages:
        if args.exclude_gems and args.game == 2:
            raise ValueError("No matching base item. For PoE 2 gems use 'pypoe gem export NAME'.")
        raise ValueError(
            "No matching export. Check the in-game or snapshot spelling and your filters."
        )


def preview_pages(pages, args: argparse.Namespace) -> str:
    """Render a read-only wikitext selection using the CLI page renderer."""
    require_pages(pages, args)
    rendered = []
    for filename, text, hold in _render(pages):
        if hold:
            review(f"{filename} · {hold}")
        rendered.append(text.rstrip("\n"))
    return "\n\n".join(rendered) + "\n"


def _build_pages(command: BuilderCommand, source, args: argparse.Namespace):
    """Check each exact operand before writing any drafts, including picker aliases."""
    if args.game != 2 or args.kind not in {"item", "area", "ascendancy", "passive"}:
        return command.build(source, args)
    if not (args.id or args.name):
        return command.build(source, args)
    from PyPoE.wiki.poe2.page_results import ExporterResult

    selector = "id" if args.id else "name"
    pages = ExporterResult()
    missing = []
    for term in getattr(args, selector):
        selection = argparse.Namespace(**(vars(args) | {selector: [term]}))
        try:
            result = command.build(source, selection)
            problems = result.failures or result.skipped
            if not result or problems:
                reason = problems[0][1] if problems else "No matching exportable record"
                if args.kind == "item":
                    reason += ". For PoE 2 gems use 'pypoe gem export NAME'."
                missing.append(f"{term!r}: {reason}")
                continue
            # Render with the original operand in scope so deferred errors
            # identify the requested record before any destination is opened.
            pages.extend(replace(page, text=page.render()) for page in result)
        except (LookupError, OSError, TypeError, ValueError) as exc:
            missing.append(f"{term!r}: {exc}")
    if missing:
        raise ValueError("Cannot export " + "; ".join(map(single_line, missing)))
    return pages


def _pages(args: argparse.Namespace) -> int:
    snapshots = set()
    if args.kind == "unique":
        from PyPoE.wiki.poe2.uniques import DATA_FILE

        snapshots.add(DATA_FILE.resolve())
        if args.unique_file is not None:
            snapshots.add(args.unique_file.expanduser().resolve())
    split = args.output_dir is not None
    target = args.output_dir if split else file_or_stdout(args.output)
    _protect_snapshots(target, snapshots)
    command = _command(args)
    image_dir = getattr(args, "images", None)
    image_format = getattr(args, "image_format", None)
    if image_format and not image_dir:
        raise UsageError("--image-format requires --images-dir DIR")
    if image_format and not re.fullmatch(r"[A-Za-z0-9]+", image_format):
        raise UsageError("Use an image format such as png, dds or md5sum")
    args.store_images = image_dir is not None
    args.convert_images = (
        (image_format if image_format == "md5sum" else "." + image_format)
        if image_format and image_format != "dds"
        else None
    )
    lua_records = getattr(args, "format", None) == "lua" and not (
        args.kind == "map" and args.map_kind != "item"
    )
    args.format = "module" if lua_records else "template"
    args.include_gems = args.game == 1
    args.exclude_gems = args.kind == "item" and (
        args.game == 2 or getattr(args, "exclude_gems", False)
    )
    args.english_file_link = getattr(args, "english_file_link", True)
    if args.game == 1:
        args.data_root = str(
            resolve_data_root(poe2=False, data_dir=args.data_dir, patch=args.patch)
        )
    elif args.kind != "unique":
        # The builder's workspace is an image destination, never a data source.
        args.data_dir = str(resolve_data_root(poe2=True, data_dir=args.data_dir, patch=args.patch))
    with _image_workspace(image_dir, target) as workspace:
        source = command.open(workspace, args)
        summarize = (
            split
            and args.game == 2
            and args.kind in {"item", "mod", "passive"}
            and args.all
            and not args.debug
        )
        with quiet_mode() if summarize else nullcontext():
            pages = _build_pages(command, source, args)
            if args.kind == "passive" and args.game == 2 and args.all and not args.alternate:
                # The release topic covers both tables. Reuse its data and translation caches.
                args.alternate = True
                alternate = _command(args)
                extra = alternate.build(alternate.open(workspace, args, source.data_context), args)
                pages.extend(extra)
                pages.skipped.extend(extra.skipped)
                pages.failures.extend(extra.failures)
        failures = getattr(pages, "failures", ())
        if failures:
            console(f"Failed to render {len(failures):,} records.", msg=Msg.error)
            for title, reason in failures if args.debug else failures[:5]:
                console(single_line(f"{title} · {reason}"), msg=Msg.error)
        if skipped := getattr(pages, "skipped", ()):
            console(f"Skipped {len(skipped):,} unsupported records.")
            for title, reason in skipped if args.debug else skipped[:5]:
                console(single_line(f"  {title} · {reason}"))
            if len(skipped) > 5 and not args.debug:
                console("Use --debug for the complete list.")
        require_pages(pages, args)
        if (lua_records or args.kind == "lua") and len(pages) > 1 and not split:
            raise ValueError("This export produces multiple Lua modules. Use --output-dir DIR.")
        if target:
            require_new(target)
        files = {}
        rendered = []
        held = 0
        for index, (filename, text, hold) in enumerate(_render(pages), 1):
            if hold:
                held += 1
                if held <= 5 or args.debug:
                    review(f"{filename} · {hold}")
            if not split:
                rendered.append(text.rstrip("\n"))
                continue
            name = page_filename(filename, f"page-{index}.wiki")
            if lua_records:
                name = name.removesuffix(".wiki").removesuffix(".txt") + ".lua"
            if hold:
                path = Path(name)
                name = f"{path.stem} - review{path.suffix}"
            key = name.casefold()
            if key in files:
                raise ValueError(f"Multiple pages map to {name!r}. Export them separately.")
            files[key] = (name, text)
    if held > 5 and not args.debug:
        review(f"needed for {held:,} drafts. Use --debug for all reasons.")
    if not split:
        write_output(rendered, target, overwrite=False)
    else:
        with new_directory(args.output_dir) as folder:
            for name, text in files.values():
                with (folder / name).open("x", encoding="utf-8") as stream:
                    stream.write(text)
        console(
            f"Saved {len(files):,} {'file' if len(files) == 1 else 'files'} in {args.output_dir}"
        )
        if held:
            console(f"Check the {held:,} files marked 'review' for incomplete data.")
    return int(bool(failures))
