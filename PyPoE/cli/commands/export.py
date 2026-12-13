"""Local exports. These commands do not connect to either wiki."""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from PyPoE.cli.arguments import (
    file_or_stdout,
    output_directory,
    page_filename,
    text_output,
    write_output,
)
from PyPoE.cli.commands.data import add_game, add_snapshot
from PyPoE.cli.data_paths import add_data_arguments
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.diagnostics import console

if TYPE_CHECKING:
    from PyPoE.wiki.poe2.batch_jobs import BuilderCommand
    from PyPoE.wiki.poe2.page_results import PageResult

# The positional terms are always exact in-game names. Other selectors get
# explicit flags, so a name that happens to look like a row number isn't ambiguous.
# Each entry provides the CLI help and the lazily imported module and parser.
_SELECTORS = {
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


def _output(parser: argparse.ArgumentParser, *, images: bool = True, lua: bool = False) -> None:
    group = parser.add_argument_group("Output")
    group.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="PATH",
        help="Save to a file (default: stdout) or use --split for a directory",
    )
    group.add_argument("--split", action="store_true", help="Write one file per page with -o DIR")

    if not lua:
        group.add_argument(
            "--format", choices=("wikitext", "lua"), help="Output format (default: wikitext)"
        )
    if not images:
        return
    group.add_argument(
        "--images", type=output_directory, metavar="DIR", help="Extract images under DIR/img"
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
            "--filter-name",
            dest="re_name",
            metavar="REGEX",
            type=_pattern,
            help="Filter by name (regular expression)",
        )
        classes = selectors.add_mutually_exclusive_group()
        classes.add_argument(
            "--class",
            dest="item_class",
            metavar="NAME",
            action="append",
            help="Filter by item class name",
        )
        classes.add_argument(
            "--class-id",
            dest="item_class_id",
            metavar="ID",
            action="append",
            help="Filter by item class ID",
        )
        selectors.add_argument(
            "--no-english-file-links",
            dest="english_file_link",
            action="store_false",
            help="Omit English image links in localized output",
        )
    elif kind == "passive":
        selectors.add_argument(
            "--alternate", action="store_true", help="Export alternate passive skills"
        )
    elif kind == "mod":
        selectors.add_argument("--domain", type=_enum_name, help="Mod group, e.g. item or tablet")
        selectors.add_argument(
            "--generation-type", type=_enum_name, help="Type, e.g. prefix or suffix"
        )
        selectors.add_argument("--game-mode", type=_enum_name, help="PoE 1 only, e.g. ruthless")


def add_exports(kinds: argparse._SubParsersAction) -> None:
    for kind, (help_text, _, _) in _SELECTORS.items():
        command = kinds.add_parser(
            kind,
            help=help_text,
            description=f"{help_text}. Choose names or one selection method.",
            epilog=(
                'Examples:\n  pypoe export item "Crude Bow"\n  pypoe export item --filter-name ".*Bow$" --split -o bows'
                if kind == "item"
                else f"Example:\n  pypoe export {kind} --rows 0 5"
            ),
        )
        _add_selection(command, kind)
        if kind in {"mastery", "incursion", "ascendancy"}:
            command.set_defaults(game=2 if kind == "ascendancy" else 1)
        else:
            add_game(command)
        add_data_arguments(command, poe1_only=kind in {"mastery", "incursion"})
        _output(command, images=kind not in {"mod", "area", "monster"})
        command.set_defaults(func=_pages, needs_config=True, kind=kind)

    kinds.add_parser(
        "lua",
        configure=_lua,
        help="Wiki Lua modules",
        epilog="Examples:\n  pypoe export lua tags -o tags.lua\n  pypoe export lua keywords --split -o keywords",
    )
    maps = kinds.add_parser(
        "map",
        help="Maps, map series and atlas data (PoE 1)",
        description=(
            "Export PoE 1 map items by name or with --all. Use --kind atlas for atlas nodes "
            "or --kind series for the complete series catalogue."
        ),
        epilog=(
            "Examples:\n  pypoe export map --kind series"
            "\n  pypoe export map --all --series Mirage"
            "\n  pypoe export map --kind atlas --series-id Necropolis"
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
    series = maps.add_mutually_exclusive_group()
    series.add_argument(
        "--series",
        dest="map_series",
        metavar="NAME",
        help="Select a series by name (items or atlas only)",
    )
    series.add_argument(
        "--series-id",
        dest="map_series_id",
        metavar="ID",
        help="Select a series by ID (items or atlas only)",
    )
    maps.add_argument(
        "--no-english-file-links",
        dest="english_file_link",
        action="store_false",
        help="Omit English image links in localized output",
    )
    _output(maps)
    add_data_arguments(maps, poe1_only=True)
    maps.set_defaults(func=_pages, needs_config=True, kind="map", game=1)

    unique = kinds.add_parser(
        "unique",
        help="Unique items from the bundled PoE 2 snapshot",
        description="Export PoE 2 uniques offline. Find exact names with pypoe data uniques.",
        epilog="Example:\n  pypoe export unique Widowhail",
    )
    unique.add_argument("name", nargs="*", metavar="NAME", help="Exact unique names")
    unique.add_argument("--all", action="store_true", help="Export every unique in the snapshot")
    add_snapshot(unique)
    _output(unique, images=False)
    unique.set_defaults(
        func=_pages,
        kind="unique",
        game=2,
        join_words=True,
        find_hint="Find names with pypoe data uniques TEXT.",
    )

    table = kinds.add_parser(
        "table",
        help="One or more DAT tables as JSON or Parquet",
        description="Give one or more table names or use --all. Find names with pypoe data tables.",
        epilog="Examples:\n  pypoe export table ItemClasses -o items.json\n  pypoe export table ItemClasses --format parquet -o tables",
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
    table.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="PATH",
        help="JSON file (default: stdout) or Parquet directory (required)",
    )
    table.add_argument("--language", metavar="NAME", help="Override the saved language")
    json_options = table.add_argument_group("JSON only")
    for flag, help_text in (
        ("--objects", "Label each value with its column name"),
        ("--compact", "Save space by removing indentation and line breaks"),
        ("--virtual-fields", "Include virtual field headers"),
        ("--record-length", "Include DAT record lengths"),
        ("--ascii", "Escape non-ASCII characters"),
    ):
        json_options.add_argument(flag, action="store_true", help=help_text)
    add_game(table)
    add_data_arguments(table)
    table.set_defaults(func=_tables, needs_config=True)

    kinds.add_parser(
        "all",
        configure=_batch,
        help="Run the PoE 2 release export suite offline",
        description="Render PoE 2 wiki pages locally without publishing.",
        epilog="Example:\n  pypoe export all -o out",
    )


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
    lua.set_defaults(func=_pages, needs_config=True, kind="lua")


def _batch(parser: argparse.ArgumentParser) -> None:
    add_data_arguments(parser)
    parser.add_argument(
        "--wiki-titles", type=Path, help="JSON title snapshot for new/existing counts"
    )
    parser.add_argument(
        "--fail-fast", action="store_true", help="Stop at the first builder or render failure"
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_dir",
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
        raise ValueError("Give one or more table names, or use --all")
    args.files = None if args.all else args.files
    if args.format == "parquet":
        if args.output in (None, Path("-")):
            raise ValueError("Parquet needs an output directory: -o DIR")
        args.target = output_directory(args.output)
        if args.ascii or args.objects or args.compact or args.virtual_fields or args.record_length:
            raise ValueError("JSON output options cannot be used with Parquet")
        return export_parquet(args)
    args.target = file_or_stdout(args.output)
    return export_json(args)


def _selection(args: argparse.Namespace) -> str:
    gem = getattr(args, "gem", None)
    if args.name and (args.id or args.rows or args.all or gem):
        raise ValueError("Use names or a selection flag, not both")
    args.start, args.end = args.rows or (0, None)
    if args.rows and not 0 <= args.start < args.end:
        raise ValueError("--rows needs 0 <= START < STOP")
    filter_id = getattr(args, "re_id", None)
    by_filter = any(
        getattr(args, key, None)
        for key in (
            "re_name",
            "item_class",
            "item_class_id",
            "domain",
            "generation_type",
            "game_mode",
        )
    ) or (filter_id and args.kind not in {"passive", "mastery"})
    if args.all and (by_filter or filter_id):
        raise ValueError("Filters select matching records directly; remove --all")
    if by_filter and (args.name or args.id or args.rows):
        raise ValueError("These filters cannot be combined with names, --id or --rows")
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
    raise ValueError("Give a name or choose a selection such as --id, --rows or --all")


def _command(args: argparse.Namespace) -> BuilderCommand:
    from importlib import import_module

    from PyPoE.wiki.poe2.batch_jobs import BuilderCommand

    kind, game = args.kind, args.game
    if kind == "unique" or (kind == "map" and args.map_kind == "item"):
        if bool(args.name) == args.all:
            raise ValueError(f"Give one or more {kind} names, or use --all")
    if kind == "unique":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        return BuilderCommand(UniquesParser, UniquesParser.all)
    if game == 2 and kind == "skill" and args.gem:
        raise ValueError("For PoE 2 gems, use 'pypoe gem export NAME' instead")
    if kind == "lua":
        from PyPoE.wiki.poe2.lua import MODULES

        modules = LUA_POE1 if game == 1 else MODULES
        if args.module not in modules:
            other = 1 if game == 2 else 2
            raise ValueError(f"Lua module {args.module!r} is only available with --game {other}.")
        if game == 2:
            builder = MODULES[args.module]
            return BuilderCommand(builder, builder.main)
        module, cls, action = "lua", LUA_POE1[args.module], "main"
    elif kind == "map":
        if args.map_kind != "item":
            if args.format:
                raise ValueError("--format only applies to map items")
            if args.name or args.all:
                raise ValueError("Map names and --all are only accepted when exporting map items")
        if args.map_kind == "series" and (
            args.map_series is not None or args.map_series_id is not None
        ):
            raise ValueError(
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
        _, module, cls = _SELECTORS[kind]
        if kind == "passive" and getattr(args, "alternate", False):
            cls = "AlternatePassiveSkillParser"
        action = _selection(args)
    if kind == "mod":
        limits = import_module(f"PyPoE.game.constants.poe{game}")
        for field, enum in (
            ("domain", "MOD_DOMAIN"),
            ("generation_type", "MOD_GENERATION_TYPE"),
            ("game_mode", "GAME_MODES"),
        ):
            if value := getattr(args, field):
                allowed = getattr(limits, enum, None) if game == 1 or field != "game_mode" else None
                if allowed is None:
                    raise ValueError(f"--{field.replace('_', '-')} is not available for PoE {game}")
                if value not in allowed.__members__:
                    raise ValueError(
                        f"Invalid --{field.replace('_', '-')}: {value!r}. Choose from {', '.join(allowed.__members__)}"
                    )
    cls = getattr(import_module(f"PyPoE.wiki.poe{game}.{module}"), cls)
    return BuilderCommand(cls, getattr(cls, action))


def _render(pages: list[PageResult] | list[dict]) -> Iterator[tuple[str | None, str]]:
    from PyPoE.wiki.poe2.page_results import PageResult

    for page in pages:
        if isinstance(page, PageResult):
            yield page.out_file, page.render()
        else:
            text = page["text"]
            yield page["out_file"], text() if callable(text) else text


def _protect_snapshots(target: Path | None, snapshots: set[Path]) -> None:
    if target is None:
        return
    for snapshot in snapshots:
        if target.resolve() == snapshot or (
            target.exists() and snapshot.exists() and target.samefile(snapshot)
        ):
            raise ValueError("Choose an output file separate from the unique snapshot.")


def _pages(args: argparse.Namespace, *, overwrite: bool = True) -> int:
    snapshots = set()
    if args.kind == "unique":
        from PyPoE.wiki.poe2.uniques import DATA_FILE

        snapshots.add(DATA_FILE.resolve())
        if args.unique_file is not None:
            snapshots.add(args.unique_file.expanduser().resolve())
    if args.split:
        if args.output in (None, Path("-")):
            raise ValueError("--split needs a directory: -o DIR")
        args.output = output_directory(args.output)
    else:
        args.output = file_or_stdout(args.output)
        _protect_snapshots(args.output, snapshots)
    if not overwrite and args.output and (args.output.exists() or args.output.is_symlink()):
        raise ValueError(f"{args.output} already exists. Choose a new destination.")
    command = _command(args)
    image_dir = getattr(args, "images", None)
    image_format = getattr(args, "image_format", None)
    if image_format and not image_dir:
        raise ValueError("--image-format requires --images DIR")
    if image_format and not re.fullmatch(r"[A-Za-z0-9]+", image_format):
        raise ValueError("Use an image format such as png, dds or md5sum")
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
    args.exclude_gems = args.kind == "item" and args.game == 2
    args.english_file_link = getattr(args, "english_file_link", True)
    workspace = str(image_dir.expanduser()) if image_dir is not None else "."
    if args.game == 1:
        args.data_root = str(
            resolve_data_root(poe2=False, data_dir=args.data_dir, patch=args.patch)
        )
    source = command.open(workspace, args)
    pages = command.build(source, args)
    if not pages:
        if args.exclude_gems:
            raise ValueError("No matching base item. For PoE 2 gems use 'pypoe gem export NAME'.")
        raise ValueError(
            "No matching export. Check the in-game or snapshot spelling and your filters."
        )
    if (lua_records or args.kind == "lua") and len(pages) > 1 and not args.split:
        destination = "--split -o DIR" if overwrite else "--output-dir DIR"
        raise ValueError(f"This export produces multiple Lua modules. Use {destination}.")
    if args.split:
        files = {}
        for index, (filename, text) in enumerate(_render(pages), 1):
            name = page_filename(filename, f"page-{index}.wiki")
            if lua_records:
                name = (name.removesuffix(".wiki").removesuffix(".txt")) + ".lua"
            key = name.casefold()
            if key in files:
                raise ValueError(f"Multiple pages map to {name!r}; export them separately")
            # Check every final filename before replacing the first draft.
            target = args.output / name
            _protect_snapshots(target, snapshots)
            if target.is_dir():
                raise ValueError(f"Expected an output file, found a directory: {target}")
            files[key] = (target, text)
        if not overwrite:
            args.output.mkdir(parents=True, exist_ok=False)
        try:
            for target, text in files.values():
                with text_output(target, overwrite=overwrite) as stream:
                    stream.write(text)
        except (OSError, ValueError, KeyboardInterrupt):
            from PyPoE.support.diagnostics import Msg

            console(f"Export incomplete. Check files in {args.output}.", msg=Msg.error)
            raise
        console(f"Saved {len(files)} {'file' if len(files) == 1 else 'files'} in {args.output}")
    else:
        write_output(
            (text.rstrip("\n") for _, text in _render(pages)), args.output, overwrite=overwrite
        )
    return 0
