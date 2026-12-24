"""Command definitions shared by the console and read-only terminal reference."""

import argparse
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import cast
lazy from collections.abc import Callable, Sequence

from pypoe import __version__
from pypoe.cli.arguments import (
    CommandGroup,
    CommandParser,
    Completion,
    add_destination,
    add_file,
    add_flag,
    add_output_dir,
    add_text,
    add_wiki_source,
    nonblank,
    nonblank_path,
    register_argument,
    register_command,
)
from pypoe.cli.data_paths import add_data_arguments, add_read_language
from pypoe.export.catalog import RESOURCES as CATALOG
from pypoe.export.catalog import SELECTORS
from pypoe.export.resources import DRAFT_EXAMPLES, RESOURCES
from pypoe.game.source.builds import DEFAULT_BUILD
lazy from pypoe.support.arguments import TerminalArgs


def _display_value(value: str) -> str:
    if not value.isprintable():
        raise argparse.ArgumentTypeError("choose a value without control characters")
    return nonblank(value)


def add_tui(commands: CommandGroup, launch: Callable[[TerminalArgs], int] | None) -> None:
    from pypoe.cli.commands.data import add_game

    example = "  pypoe tui table --game 1 --data-dir tests/fixtures/minimal_data"
    tui = commands.add_parser(
        "tui",
        usage="%(prog)s [table --data-dir DIR [OPTIONS]]",
        help="Browse gems, items, uniques and tables in a terminal",
        description=(
            "Browse local data or bundled uniques. Graphics terminals load wiki cards and gem artwork online; use --offline for local previews only. Choose Game data on Home to manage builds. "
            "Esc goes back, Ctrl+Q quits. "
            "Requires the optional tui extra."
        ),
        epilog=f"Examples (second from the checkout):\n  pypoe tui\n{example}",
    )
    tui.set_defaults(func=launch)
    table = tui.commands("view").add_parser(
        "table",
        help="Preview local DAT rows or save a new JSON file",
        description=(
            "Search bundled schema names, then preview a table from the directory you supply. "
            "Saved display and language preferences apply; no installation discovery or downloads. Not all tables may be present. "
            "Esc returns to Home."
        ),
        epilog=f"Example from the checkout:\n{example}",
    )
    add_game(table)
    register_argument(
        table,
        "--data-dir",
        type=_display_value,
        required=True,
        metavar="DIR",
        help="Local game or build folder",
    )
    register_argument(
        table,
        "--language",
        type=_display_value,
        metavar="NAME",
        help="Table language (default: saved language or English)",
    )
    table.set_defaults(func=launch)


def command_tree(
    *,
    color: bool = True,
    launch: Callable[[TerminalArgs], int] | None = None,
    guide: Callable[[argparse.Namespace], int] | None = None,
) -> CommandParser:
    from pypoe.cli.commands import data
    from pypoe.cli.commands.settings import add_config

    parser = CommandParser(
        prog="pypoe",
        color=color,
        description="Read Path of Exile game data and prepare wiki edits.",
        epilog=(
            "First time? Run pypoe start for a guided draft.\n\nTry it offline:\n"
            "  pypoe unique find hail\n"
            "  pypoe unique export Widowhail\n"
            "  pypoe table find Item\n\n"
            "Run pypoe RESOURCE ACTION --help for examples."
        ),
    )
    register_argument(
        parser,
        "-V",
        "--version",
        action="version",
        version=f"PyPoE {__version__}",
        help="Show the installed version",
    )
    register_argument(
        parser,
        "--completion",
        action=Completion,
        choices=("bash", "zsh", "fish", "powershell"),
        metavar="SHELL",
        help="Print completions for %(choices)s",
    )
    commands = parser.commands(
        "task",
        groups={
            "Get started": ("start", "tui", "config"),
            "Find and export": tuple(RESOURCES),
            "Other exports": (
                *[kind for kind in SELECTORS if kind != "item"],
                "map",
                "module",
                "batch",
            ),
            "Game data": ("build", "schema"),
            "Wiki review and publishing": ("wiki", "site"),
        },
    )
    start = commands.add_parser(
        "start",
        help="Make a wiki draft step by step",
        description="Choose a PoE 2 unique item, base item or gem. Save a local draft or print it. Nothing is published.",
        epilog='Examples:\n  pypoe start\n  pypoe start unique hail\n  pypoe start gem "Ice Nova"',
    )
    register_argument(
        start,
        "resource",
        nargs="?",
        choices=tuple(DRAFT_EXAMPLES),
        help="Skip the first question and start with this resource",
    )
    add_text(start, "query", "TEXT", "Name or part of a name", nargs="?")
    add_data_arguments(start)
    start.set_defaults(func=guide)
    add_tui(commands, launch)
    add_config(commands)
    local = {
        "unique": "Find unique items and export drafts offline",
        **{kind: resource.help for kind, resource in SELECTORS.items()},
        "table": "Look up table names or export DAT records",
        "map": CATALOG["map"].help,
        "module": "Named wiki Lua modules",
        "batch": "Batch export of wiki drafts",
    }
    for kind, summary in local.items():
        register_command(
            commands, kind, help=summary, description=summary + ".", configure=partial(_local, kind)
        )
    register_command(
        commands,
        "gem",
        configure=_gems,
        help="Find, export, package or check PoE 2 gems",
        description=f"Use a local PoE 2 build. To download the default build:\n  pypoe build download --patch {DEFAULT_BUILD.value}",
        epilog='Examples:\n  pypoe gem find ice\n  pypoe gem export "Ice Nova"\n  pypoe gem inspect "Ice Nova"\n  pypoe gem check --format json -o audit.json',
    )
    data.add_build(commands)
    data.add_schema(commands)
    register_command(
        commands,
        "wiki",
        configure=_wiki,
        help="Compare, review, publish and verify wiki changes",
        description="Only wiki publish writes to the site. Save an approval with wiki review first.",
        epilog="Examples:\n  pypoe wiki compare --topic item --live\n  pypoe wiki review RUN\n  pypoe wiki audit --live --output-dir audit",
    )
    register_command(
        commands,
        "site",
        configure=_site,
        help="Export the wiki modules, templates and CSS",
        description="Save local copies of the PoE2Wiki modules, templates and CSS.",
        epilog="Example:\n  pypoe site export --output-dir readers",
    )
    return parser


def _local(kind: str, resource: CommandParser) -> None:
    from pypoe.cli.commands.data import add_find
    from pypoe.cli.commands.export import add_export

    actions = resource.commands("action")
    if kind in RESOURCES:
        add_find(actions, kind)
    add_export(actions, kind)
    resource.epilog = "Show options and examples:\n" + "\n".join(
        f"  {command.prog} --help" for command in actions.choices.values()
    )


def _native(args: argparse.Namespace) -> int:
    from pypoe.game.source import native

    # The console runner already applied --mem to this process and its children.
    words = iter(cast("Sequence[str]", args.argv))
    command: list[str] = []
    for word in words:
        if word == "--":
            command.extend((word, *words))
            break
        if word == "--mem":
            _ = next(words)
        elif not word.startswith("--mem="):
            command.append(word)
    return native.run(*command, report=True).returncode


def _gem_check(parser: CommandParser) -> None:
    add_destination(parser)
    register_argument(
        parser,
        "--format",
        choices=("summary", "json"),
        default="summary",
        help="Output format (default: summary)",
    )
    register_argument(
        parser,
        "--baseline",
        type=nonblank_path,
        metavar="REPORT.json",
        help="Compare with a previous error-free gem audit",
    )
    add_flag(parser, "--fail-on-change", "Exit nonzero on any difference from --baseline")


def _gem_inspect(command: CommandParser) -> None:
    add_destination(command)
    add_read_language(command)
    add_file(command, "--article", "Unmodified UTF-8 article wikitext")
    register_argument(
        command,
        "--base-revision",
        type=int,
        metavar="ID",
        help="Wiki revision of the article snapshot",
    )


def _gem_export(task: CommandParser, *, package: bool) -> None:
    add_text(
        task,
        "--effect",
        "ID",
        "Select one exact granted-effect ID (default: all matching variants)",
    )
    if package:
        from pypoe.cli.commands.gem_package import export_gem_package

        add_output_dir(task, "Save wikitext and art in a new directory", required=True)
        add_read_language(task)
        add_flag(
            task, "--allow-download", "Download missing artwork bundles from the matching game CDN"
        )
        task.set_defaults(func=export_gem_package, needs_config=True)
    else:
        add_destination(task, directory=True)
        task.set_defaults(allow_download=False)
        add_read_language(task)


def _gems(gem: CommandParser) -> None:
    from pypoe.cli.commands.data import add_find

    actions = gem.commands("action")
    add_find(actions, "gem")
    for name, configure, summary, example in (
        (
            "check",
            _gem_check,
            "Check every gem against game data",
            "check --format json -o audit.json",
        ),
        (
            "inspect",
            _gem_inspect,
            "Read raw game records as JSON",
            'inspect "Ice Nova"',
        ),
        (
            "export",
            partial(_gem_export, package=False),
            "Make a gem infobox or save all gem drafts",
            'export -o ice.wiki "Ice Nova"\n  pypoe gem export --all --output-dir gems',
        ),
        (
            "package",
            partial(_gem_export, package=True),
            "Save an infobox and artwork in a new directory",
            'package --output-dir ice "Ice Nova"',
        ),
    ):
        task = actions.add_parser(
            name,
            configure=configure,
            help=summary,
            description=summary,
            epilog=("Examples" if "\n" in example else "Example") + f":\n  pypoe gem {example}",
        )
        if name != "package":
            task.set_defaults(func=_native)
        if name != "check":
            selection = task.add_mutually_exclusive_group(required=True)
            register_argument(
                selection,
                "gem",
                nargs="?",
                metavar="NAME",
                help="One exact gem name (quote spaces)",
            )
            register_argument(
                selection, "--id", dest="gem_id", metavar="ID", help="Exact base metadata ID"
            )
            if name == "export":
                add_flag(selection, "--all", "Save all gem drafts and checks in --output-dir")
        add_data_arguments(task)


@dataclass(slots=True)
class _AuditRequest:
    snapshot: Path | None
    login_reader: bool
    game: int
    output: Path | None
    cache: Path


def _audit(args: argparse.Namespace) -> int:
    from pypoe.wiki.audit import audit_command

    request = _AuditRequest(
        snapshot=cast("Path | None", getattr(args, "snapshot", None)),
        login_reader=cast("bool", getattr(args, "login_reader", False)),
        game=cast("int", getattr(args, "game", 2)),
        output=cast("Path | None", getattr(args, "output", None)),
        cache=cast("Path", args.cache),
    )
    return audit_command(request)


def _wiki(wiki: CommandParser) -> None:
    from pypoe.cli.commands.data import add_game
    from pypoe.cli.commands.wiki import add_commands

    actions = wiki.commands("action")
    add_commands(actions)
    audit = actions.add_parser(
        "audit",
        help="Find missing fields, requested pages and editor notes",
        description="Read live wiki content or a saved snapshot. No game installation required.",
        epilog="Example:\n  pypoe wiki audit --live --output-dir audit",
    )
    add_wiki_source(audit)
    add_output_dir(
        audit, "Empty report directory (default: poe2wiki-audit or poewiki-audit)", dest="output"
    )
    add_game(audit)
    audit.set_defaults(func=_audit)


def _site(site: CommandParser) -> None:
    task = site.commands("action").add_parser(
        "export",
        help="Extract the reader kit in install order",
        description="Save the PoE2Wiki reader kit. Never publishes.",
        epilog="Example:\n  pypoe site export --output-dir site",
    )
    add_output_dir(
        task,
        "Empty destination directory (default: %(default)s)",
        dest="output",
        default=Path("poe2wiki-site"),
    )
    add_flag(task, "--live", "Include diffs against live wiki revisions")
    task.set_defaults(func=_export_site)


@dataclass(slots=True)
class _SiteRequest:
    output: Path
    live: bool


def _export_site(args: argparse.Namespace) -> int:
    from pypoe.wiki.poe2.site import site_command

    request = _SiteRequest(
        output=cast("Path", getattr(args, "output", Path("poe2wiki-site"))),
        live=cast("bool", getattr(args, "live", False)),
    )
    return site_command(request)
