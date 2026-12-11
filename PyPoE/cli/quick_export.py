"""Short, local-only commands for the most common PoE 2 exports."""

import argparse
from pathlib import Path

from PyPoE.cli.console import Msg, console
from PyPoE.cli.data_paths import add_data_arguments
from PyPoE.cli.export_config import config
from PyPoE.support.atomic import atomic_output
from PyPoE.table_export.json import JSONExportHandler
from PyPoE.wiki.poe2.items import ItemsParser
from PyPoE.wiki.poe2.runner import BuilderCommand
from PyPoE.wiki.poe2.skills import SkillParser
from PyPoE.wiki.poe2.uniques import UniquesParser


def _export(args: argparse.Namespace) -> int:
    # Builders share their selection and rendering with the full wiki CLI.
    term = " ".join(args.name)
    args.name = [term]
    temp_dir = config.option.get("temp_dir") or "."
    builder = args.builder_command
    source = builder.open(temp_dir, args)
    pages = builder.build(source, args)
    if not pages:
        hint = " Check the in-game spelling."
        if builder.parser_class is ItemsParser:
            hint += " For a unique item, use pypoe unique NAME."
        console(f"No export for {term!r}.{hint}", msg=Msg.error, raw=True)
        return 1
    text = "\n\n".join(page.render().rstrip("\n") for page in pages) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        target = args.output.expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(target) as temporary:
            temporary.write_text(text, encoding="utf-8")
        console(f"Wrote {target}", msg=Msg.default, raw=True)
    return 0


def add_quick_exports(commands: argparse._SubParsersAction) -> None:
    for key, help_text, example, builder in (
        (
            "gem",
            "Export a skill gem by name",
            '"Falling Thunder"',
            BuilderCommand(SkillParser, SkillParser.by_gem),
        ),
        (
            "item",
            "Export an item or gem as an Item template",
            '"Blacksmith\'s Whetstone"',
            BuilderCommand(ItemsParser, ItemsParser.by_name),
        ),
        (
            "unique",
            "Preview a unique from the bundled snapshot",
            "Widowhail",
            BuilderCommand(UniquesParser, UniquesParser.all),
        ),
    ):
        command = commands.add_parser(
            key,
            help=help_text,
            description=f"{help_text} (PoE 2). Prints wikitext unless you choose an output file. Never edits the wiki.",
            epilog=f"Example: pypoe {key} {example}",
        )
        command.add_argument(
            "name", metavar="NAME", nargs="+", help="In-game name (one item or gem)"
        )
        _add_output_arguments(command)
        command.add_argument(
            "--format",
            choices=("template", "module"),
            default="template",
            help="Output as a wiki template (default) or Lua data",
        )
        if key != "unique":
            add_data_arguments(command)
        command.set_defaults(
            func=_export,
            builder_command=builder,
            needs_config=key != "unique",
            output_only=True,
            store_images=False,
            english_file_link=False,
            include_gems=key == "item",
            unique_file=None,
        )

    table = commands.add_parser(
        "table",
        help="Export one game data table as JSON",
        description="Print one PoE 2 game data table as JSON. Use --poe1 for Path of Exile 1.",
        epilog="Example: pypoe table ItemClasses -o item-classes.json",
    )
    table.add_argument("table_name", metavar="TABLE", help="Table name, e.g. ItemClasses")
    table.add_argument(
        "--poe1",
        dest="schema",
        action="store_const",
        const="stable",
        help="Use Path of Exile 1 data instead",
    )
    _add_output_arguments(table)
    add_data_arguments(table)
    table.set_defaults(
        func=_export_table,
        needs_config=True,
        output_only=True,
        schema="poe2",
        language=None,
        ascii=False,
        use_object_format=False,
        include_virtual_fields=False,
        include_record_length=False,
    )


def _add_output_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "-o", "--output", type=Path, metavar="FILE", help="Write to a file instead of printing"
    )
    command.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Hide progress and warnings",
    )


def _export_table(args: argparse.Namespace) -> int:
    args.files = [args.table_name]
    args.target = args.output
    return JSONExportHandler().handle(args)
