"""Local exports. These commands do not connect to either wiki."""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterator
from pathlib import Path

from PyPoE.cli.data_commands import add_game, add_schema
from PyPoE.cli.data_paths import add_data_arguments, resolve_data_root
from PyPoE.support.atomic import atomic_output
from PyPoE.table_export.command import schema_version
from PyPoE.wiki.poe2.page import PageResult
from PyPoE.wiki.poe2.runner import BuilderCommand

# The positional terms are always exact in-game names. Other selectors get
# explicit flags, so a name that happens to look like a row number isn't ambiguous.
_SELECTORS = {
    "item": "Items and gems",
    "skill": "Skills and granted effects",
    "mod": "Modifiers",
    "passive": "Passive skills",
    "area": "Areas",
    "monster": "Monsters",
    "ascendancy": "Ascendancies (PoE 2)",
    "mastery": "Passive masteries (PoE 1)",
    "incursion": "Incursion rooms (PoE 1)",
}
_LUA_COMMON = {
    "ot": "OTStatsParser",
    "minimap": "MinimapIconsParser",
    "monster": "MonsterParser",
    "packs": "MonsterPackParser",
}
_LUA_POE2 = {"keywords": "KeywordParser", "tags": "TagsParser", "gemtags": "GemTagsParser"}
_LUA_POE1 = {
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


def _output(parser: argparse.ArgumentParser, *, pages: bool = False) -> None:
    group = parser.add_mutually_exclusive_group() if pages else parser
    group.add_argument(
        "-o", "--output", type=Path, metavar="PATH", help="Write to a file instead of stdout"
    )
    if pages:
        group.add_argument(
            "--output-dir",
            type=Path,
            metavar="DIR",
            help="Write separate files into this directory",
        )


def _format(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format", choices=("wikitext", "lua"), help="Output format (default: wikitext)"
    )


def _images(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--images", type=Path, metavar="DIR", help="Extract images under DIR/img")
    parser.add_argument(
        "--image-format",
        metavar="FORMAT",
        help="Convert extracted images (e.g. png or md5sum; default: dds)",
    )


def _add_selection(parser: argparse.ArgumentParser, kind: str) -> None:
    parser.add_argument(
        "name", nargs="*", metavar="NAME", help="Exact in-game names (quote names with spaces)"
    )
    selection = parser.add_mutually_exclusive_group()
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
            help="Select a PoE 1 gem by name (repeatable); for PoE 2 use export gem",
        )
        parser.add_argument(
            "--include-gems",
            dest="allow_skill_gems",
            action="store_true",
            help=argparse.SUPPRESS,
        )
    if kind in {"item", "mod", "area", "monster", "passive", "mastery"}:
        parser.add_argument(
            "--filter-id",
            dest="re_id",
            metavar="REGEX",
            help="Filter by game ID (regular expression)",
        )
    if kind == "item":
        parser.add_argument(
            "--filter-name",
            dest="re_name",
            metavar="REGEX",
            help="Filter by name (regular expression)",
        )
        classes = parser.add_mutually_exclusive_group()
        classes.add_argument(
            "--class", dest="item_class", action="append", help="Filter by item class name"
        )
        classes.add_argument(
            "--class-id", dest="item_class_id", action="append", help="Filter by item class ID"
        )
        parser.add_argument(
            "--no-english-file-links",
            dest="english_file_link",
            action="store_false",
            help="Omit English image links in localized output",
        )
    elif kind == "passive":
        parser.add_argument(
            "--alternate", action="store_true", help="Export alternate passive skills"
        )
    elif kind == "mod":
        parser.add_argument("--domain", help="Filter by mod domain")
        parser.add_argument("--generation-type", help="Filter by mod generation type")
        parser.add_argument("--game-mode", help="Filter by game mode (PoE 1 only)")


def add_exports(commands: argparse._SubParsersAction) -> None:
    from PyPoE.cli import gem_review
    from PyPoE.wiki.poe2.batch import add_batch_arguments

    export = commands.add_parser(
        "export",
        help="Export locally without editing the wiki",
        epilog=(
            'Examples:\n  pypoe export gem "Falling Thunder" --patch BUILD -o falling-thunder\n'
            "  pypoe export table ItemClasses BaseItemTypes -o tables.json\n"
            "  pypoe export unique Widowhail"
        ),
    )
    kinds = export.commands()
    for kind, help_text in _SELECTORS.items():
        command = kinds.add_parser(kind, help=help_text)
        _output(command, pages=True)
        _format(command)
        if kind not in {"mod", "area", "monster"}:
            _images(command)
        add_game(command, default=1 if kind in {"mastery", "incursion"} else 2)
        add_data_arguments(command, pin_local=kind == "item")
        _add_selection(command, kind)
        command.set_defaults(func=_pages, needs_config=True, kind=kind)

    lua = kinds.add_parser("lua", help="Wiki Lua modules")
    lua.add_argument("module", choices=sorted(_LUA_COMMON | _LUA_POE1 | _LUA_POE2))
    _output(lua, pages=True)
    _images(lua)
    add_game(lua)
    add_data_arguments(lua)
    lua.set_defaults(func=_pages, needs_config=True, kind="lua")

    maps = kinds.add_parser("map", help="Maps, map series, and atlas data (PoE 1)")
    maps.add_argument("name", nargs="*", metavar="NAME", help="Exact map names; omit for all")
    maps.add_argument(
        "--kind", dest="map_kind", choices=("item", "series", "atlas"), default="item"
    )
    series = maps.add_mutually_exclusive_group()
    series.add_argument("--series", dest="map_series", help="Select a map series by name")
    series.add_argument("--series-id", dest="map_series_id", help="Select a map series by ID")
    maps.add_argument("--no-english-file-links", dest="english_file_link", action="store_false")
    _output(maps, pages=True)
    _format(maps)
    _images(maps)
    add_data_arguments(maps)
    maps.set_defaults(func=_pages, needs_config=True, kind="map", game=1)

    unique = kinds.add_parser(
        "unique", help="Unique items from the bundled snapshot (no game data needed)"
    )
    unique.add_argument(
        "name", nargs="*", metavar="NAME", help="Exact unique names; omit to export all"
    )
    unique.add_argument(
        "--snapshot", dest="unique_file", type=Path, help="Read a different unique snapshot"
    )
    _format(unique)
    _output(unique, pages=True)
    unique.set_defaults(func=_pages, kind="unique", game=2)

    from PyPoE.cli import gem_audit, gem_package

    gem = kinds.add_parser("gem", help="PoE 2 compact gem infobox and official artwork")
    gem_package.add_arguments(gem)
    audit = kinds.add_parser("gem-audit", help="Check PoE 2 gem exports against one client build")
    gem_audit.add_arguments(audit)

    source = kinds.add_parser(
        "source", help="Raw PoE 2 gem data and optional offline article review"
    )
    gem_review.add_arguments(source)

    table = kinds.add_parser("table", help="One or more DAT tables as JSON or Parquet")
    table.add_argument("files", nargs="*", metavar="TABLE", help="Table names or client paths")
    table.add_argument(
        "--all", action="store_true", help="Export every schema table present locally"
    )
    table.add_argument(
        "--format", choices=("json", "parquet"), default="json", help="Default: JSON"
    )
    table.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="PATH",
        help="JSON file (default: stdout) or Parquet directory (required)",
    )
    table.add_argument("--language", help="Override the saved language")
    table.add_argument(
        "--use-object-format", action="store_true", help="JSON rows keyed by column name"
    )
    table.add_argument(
        "--include-virtual-fields",
        action="store_true",
        help="Include virtual field headers in JSON",
    )
    table.add_argument(
        "--include-record-length", action="store_true", help="Include DAT record lengths in JSON"
    )
    table.add_argument("--ascii", action="store_true", help="Escape non-ASCII characters in JSON")
    add_game(table)
    add_schema(table)
    add_data_arguments(table)
    table.set_defaults(func=_tables, needs_config=True)

    batch = kinds.add_parser("all", help="Run the PoE 2 release export suite offline")
    add_data_arguments(batch)
    add_batch_arguments(batch)


def _tables(args: argparse.Namespace) -> int:
    from PyPoE.table_export.json import JSONExportHandler
    from PyPoE.table_export.parquet import ParquetExportHandler

    if args.all == bool(args.files):
        raise ValueError("Give one or more table names, or use --all")
    args.files = None if args.all else args.files
    args.target = args.output if args.output != Path("-") else None
    if args.format == "parquet":
        if args.target is None:
            raise ValueError("Parquet needs an output directory: -o DIR")
        if (
            args.ascii
            or args.use_object_format
            or args.include_virtual_fields
            or args.include_record_length
        ):
            raise ValueError("JSON output options cannot be used with Parquet")
        return ParquetExportHandler().handle(args)
    return JSONExportHandler().handle(args)


def _selection(args: argparse.Namespace) -> str:
    gem = getattr(args, "gem", None)
    if args.name and (args.id or args.rows or args.all or gem):
        raise ValueError("Choose one of names, --id, --rows, --all or --gem")
    args.start, args.end = args.rows or (0, None)
    if args.rows and not 0 <= args.start < args.end:
        raise ValueError("--rows needs 0 <= START < STOP")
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
    ) or (getattr(args, "re_id", None) and args.kind not in {"passive", "mastery"})
    if by_filter and (args.name or args.id or args.rows):
        raise ValueError("These filters cannot be combined with names, --id or --rows")
    if by_filter:
        return "by_filter"
    if gem:
        args.name = gem
        return "by_gem"
    if args.id:
        args.monster_id = args.skill_id = args.id
        return "by_id"
    if args.name:
        args.monster_name = args.name
        return "by_name"
    if args.rows or args.all or getattr(args, "re_id", None):
        return "by_rowid"
    raise ValueError("Give a name or choose a selection such as --id, --rows or --all")


def _command(args: argparse.Namespace) -> BuilderCommand:
    from importlib import import_module

    kind, game = args.kind, args.game
    if kind == "unique":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        return BuilderCommand(UniquesParser, UniquesParser.all)
    if game == 2 and kind == "skill" and (args.gem or args.allow_skill_gems):
        raise ValueError("For PoE 2 gems, use 'pypoe export gem NAME' instead")
    required_game = {"ascendancy": 2, "mastery": 1, "incursion": 1}.get(kind)
    if required_game and game != required_game:
        raise ValueError(f"{kind} requires --game {required_game}")
    if kind == "lua":
        modules = _LUA_COMMON | (_LUA_POE1 if game == 1 else _LUA_POE2)
        if args.module not in modules:
            raise ValueError(f"Lua module {args.module!r} is not available for PoE {game}")
        module, cls, action = "lua", modules[args.module], "main"
    elif kind == "map":
        if args.map_kind != "item" and args.name:
            raise ValueError("Map names are only accepted when exporting map items")
        module, cls = "maps", "MapsParser"
        action = {
            "item": "export_maps",
            "series": "export_map_series",
            "atlas": "export_atlas_nodes",
        }[args.map_kind]
    else:
        module, cls = {
            "item": ("items", "ItemsParser"),
            "skill": ("skills", "SkillParser"),
            "mod": ("mods", "ModParser"),
            "area": ("areas", "AreaParser"),
            "monster": ("monsters", "MonsterParser"),
            "ascendancy": ("ascendancies", "AscendancyParser"),
            "passive": (
                "passives",
                "AlternatePassiveSkillParser"
                if getattr(args, "alternate", False)
                else "PassiveSkillParser",
            ),
            "mastery": ("masteries", "MasteryParser"),
            "incursion": ("incursion", "IncursionRoomParser"),
        }[kind]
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
                        f"Invalid {field}: {value!r}. Choose from {', '.join(allowed.__members__)}"
                    )
    cls = getattr(import_module(f"PyPoE.wiki.poe{game}.{module}"), cls)
    return BuilderCommand(cls, getattr(cls, action))


def _render(pages: list[PageResult] | list[dict]) -> Iterator[tuple[str | None, str]]:
    for page in pages:
        if isinstance(page, PageResult):
            yield page.out_file, page.render()
        else:
            text = page["text"]
            yield page["out_file"], text() if callable(text) else text


def _write(path: Path, text: str) -> None:
    path = path.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as temporary:
        temporary.write_text(text, encoding="utf-8")


def _pages(args: argparse.Namespace) -> int:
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
    args.include_gems = True
    args.english_file_link = getattr(args, "english_file_link", True)
    workspace = str(image_dir.expanduser()) if image_dir is not None else "."
    if args.game == 1:
        args.dat_version = schema_version(args.game, None)
        args.data_root = str(
            resolve_data_root(
                poe2=False, data_dir=args.data_dir, patch=args.patch, version=args.dat_version
            )
        )
    source = command.open(workspace, args)
    pages = list(_render(command.build(source, args)))
    if not pages:
        raise ValueError(
            "No matching export. Check the in-game or snapshot spelling and your filters."
        )
    if lua_records and len(pages) > 1 and args.output_dir is None:
        raise ValueError("Export multiple Lua records with --output-dir (one module per file)")
    if args.output_dir is not None:
        files = {}
        for index, (filename, text) in enumerate(pages, 1):
            fallback = f"page-{index}.wiki"
            name = (
                re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename or fallback).strip(" .") or fallback
            )
            if lua_records:
                name = (name.removesuffix(".wiki").removesuffix(".txt")) + ".lua"
            if name.casefold() in files:
                raise ValueError(f"Multiple pages map to {name!r}; export them separately")
            files[name.casefold()] = (name, text)
        for name, text in files.values():
            _write(args.output_dir / name, text)
    else:
        text = "\n\n".join(text.rstrip("\n") for _, text in pages) + "\n"
        if args.output is None or args.output == Path("-"):
            print(text, end="")
        else:
            _write(args.output, text)
    return 0
