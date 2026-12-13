"""The PyPoE command line: one parser, organized by task."""

import argparse
import sys
import warnings
from collections.abc import Sequence
from contextlib import nullcontext, redirect_stdout, suppress
from pathlib import Path

from colorama import colorama_text

from PyPoE import __version__
from PyPoE.cli.arguments import CommandParser, Completion, Words, output_directory
from PyPoE.cli.console import run
from PyPoE.cli.data_paths import add_data_arguments, parse_patch
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2


def _start(args: argparse.Namespace) -> int:
    from PyPoE.cli.guide import start

    return start(args)


def _update(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.wiki_update import update

    return update(args)


def _site(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.site import site_command

    return site_command(args)


def _parser() -> CommandParser:
    from PyPoE.cli.commands.settings import add_settings

    parser = CommandParser(
        prog="pypoe",
        description="Read Path of Exile game data and prepare wiki edits.",
        epilog=(
            "First time? Run pypoe start for a guided draft.\n\nTry it offline:\n"
            "  pypoe export unique Widowhail\n"
            "  pypoe data tables Item\n\n"
            "Run pypoe help COMMAND or pypoe COMMAND --help for examples."
        ),
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"PyPoE {__version__}",
        help="Show the installed version",
    )
    parser.add_argument(
        "--completion",
        action=Completion,
        choices=("bash", "zsh", "fish", "powershell"),
        metavar="SHELL",
        help="Print completions for %(choices)s",
    )
    commands = parser.commands("task")
    start = commands.add_parser(
        "start",
        help="Make a wiki draft step by step",
        description="Choose a PoE 2 unique, base item or gem. Save a local draft or print it. Nothing is published.",
        epilog="Example:\n  pypoe start",
    )
    add_data_arguments(start)
    start.set_defaults(func=_start)
    commands.add_parser(
        "export",
        configure=_exports,
        help="Export tables, wiki pages or Lua modules locally",
        description="Write to stdout or save with -o. No wiki edits. For PoE 2 gems, use pypoe gem export.",
        epilog=(
            'Examples:\n  pypoe export item "Crude Bow"\n'
            "  pypoe export table ItemClasses BaseItemTypes -o tables.json\n"
            "  pypoe export unique Widowhail"
        ),
    )
    commands.add_parser(
        "data",
        configure=_data,
        help="Find names and tables or download game data",
        description="Search offline, download a client build or generate a schema.",
        epilog=(
            "Examples:\n  pypoe data uniques hail\n  pypoe data items bow\n  pypoe data gems ice\n  pypoe data tables Item\n"
            f"  pypoe data download {DEFAULT_BUILD.value} --table ItemClasses\n"
            "  pypoe export table ItemClasses"
        ),
    )
    commands.add_parser(
        "gem",
        configure=_gems,
        help="Export, inspect or check PoE 2 gems",
        description=f"Use a local PoE 2 build. Download the default build with\n  pypoe data download {DEFAULT_BUILD.value}",
        epilog='Examples:\n  pypoe gem check -o audit.json\n  pypoe gem inspect "Ice Nova"\n  pypoe gem export "Ice Nova" -o ice-nova',
    )
    commands.add_parser(
        "update",
        configure=_updates,
        help="Preview changes to PoE2Wiki or publish edits",
        description="Preview changes without signing in. Only publish FILE and run --publish write to PoE2Wiki.",
        epilog='Examples:\n  pypoe update preview "Crude Bow" -o edits.json\n  pypoe update run --only gems\n  pypoe update audit -o audit',
    )
    add_settings(commands)
    return parser


def _exports(export: CommandParser) -> None:
    from PyPoE.cli.commands.export import add_exports

    add_exports(export.commands())


def _data(data: CommandParser) -> None:
    from PyPoE.cli.commands.data import add_data_commands

    add_data_commands(data.commands())


def _gem_check(task: CommandParser) -> None:
    from PyPoE.cli.commands.gem_audit import add_arguments

    add_arguments(task)


def _gem_export(task: CommandParser) -> None:
    from PyPoE.cli.commands.gem_package import add_arguments

    add_arguments(task)


def _gems(gem: CommandParser) -> None:
    from PyPoE.cli.commands import gem_review

    tasks = gem.commands()
    for name, configure, help_text, example in (
        ("check", _gem_check, "Check every gem against the game data", "check -o audit.json"),
        (
            "inspect",
            gem_review.add_arguments,
            "Read raw game records as JSON",
            'inspect "Ice Nova"',
        ),
        (
            "export",
            _gem_export,
            "Print or save an infobox, optionally with artwork",
            'export "Ice Nova"\n  pypoe gem export "Ice Nova" --text ice-nova.wiki\n  pypoe gem export "Ice Nova" -o ice-nova',
        ),
    ):
        task = tasks.add_parser(
            name,
            configure=configure,
            help=help_text,
            description=help_text,
            epilog=f"Example:\n  pypoe gem {example}",
        )
        if name != "check":
            task.add_argument(
                "gem",
                action=Words,
                nargs="+",
                metavar="NAME_OR_ID",
                help="Gem name or base metadata ID",
            )
        task.add_argument(
            "--patch",
            type=parse_patch,
            default=DEFAULT_BUILD,
            metavar="BUILD",
            help=f"Exact client build (default: {DEFAULT_BUILD.value})",
        )
        task.add_argument(
            "--data-dir", metavar="DIR", help="Read this build from a local game folder"
        )


def _audit(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.publishing.audit import audit_command

    return audit_command(args)


def _release(task: CommandParser) -> None:
    from PyPoE.cli.commands.wiki_release import add_arguments

    add_arguments(task)


def _updates(update: CommandParser) -> None:
    actions = update.commands()
    preview = actions.add_parser(
        "preview",
        help="Preview changes to existing articles",
        description="Compare existing Item articles with game data. Downloads missing data and shows a diff without signing in.",
        epilog='Example:\n  pypoe update preview "Crude Bow" -o edits.json',
    )
    preview.add_argument("pages", nargs="+", metavar="PAGE", help="Existing wiki page titles")
    preview.add_argument(
        "--patch",
        type=parse_patch,
        default=DEFAULT_BUILD,
        metavar="BUILD",
        help=f"Exact PoE 2 build (default: {DEFAULT_BUILD.value})",
    )
    preview.add_argument(
        "--field",
        action="append",
        metavar="NAME",
        help="Limit changes to an Item field (repeatable)",
    )
    preview.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE",
        help="Save a plan to a new file for review and publication",
    )
    preview.set_defaults(func=_update, plan=None)
    publish = actions.add_parser(
        "publish",
        help="Publish a reviewed plan",
        description="Apply a reviewed plan to PoE2Wiki. Checks the original revisions before signing in.",
        epilog="Example:\n  pypoe update publish edits.json",
    )
    publish.add_argument(
        "plan", type=Path, metavar="FILE", help="Reviewed plan from update preview -o FILE"
    )
    publish.add_argument(
        "--no-input", action="store_true", help="Require credentials from the environment"
    )
    publish.set_defaults(func=_update)
    audit = actions.add_parser(
        "audit",
        help="Find missing fields, requested pages and editor notes",
        description="Read live wiki content or a saved snapshot without a login or game installation.",
        epilog="Example:\n  pypoe update audit -o audit",
    )
    audit.add_argument(
        "-o",
        "--output",
        type=output_directory,
        default=Path("poe2wiki-audit"),
        metavar="DIR",
        help="Empty report directory (default: %(default)s)",
    )
    audit.add_argument(
        "--snapshot",
        type=Path,
        metavar="FILE",
        help="Read pages.jsonl.gz from an earlier audit offline",
    )
    audit.add_argument(
        "--cache",
        type=Path,
        default=DEFAULT_CACHE_POE2 / "wiki-pages.sqlite3",
        metavar="FILE",
        help="Keep fetched revisions for incremental refreshes and interrupted imports",
    )
    audit.set_defaults(func=_audit)
    actions.add_parser(
        "run",
        configure=_release,
        help="Compare a build with the wiki and prepare or apply a release",
        description="Compare game data with PoE2Wiki. Downloads missing data and previews changes by default.",
        epilog="Preview examples:\n  pypoe update run --only gems\n  pypoe update run --only items mods --create",
    )
    site = actions.add_parser(
        "site",
        help="Extract the wiki modules, template wrappers and CSS",
        description="Write the PoE2Wiki reader kit in install order. Never publishes.",
        epilog="Example:\n  pypoe update site -o site",
    )
    site.add_argument(
        "-o",
        "--output",
        type=output_directory,
        default=Path("poe2wiki-site"),
        metavar="DIR",
        help="Empty destination directory (default: %(default)s)",
    )
    site.add_argument(
        "--check", action="store_true", help="Include diffs against live wiki revisions"
    )
    site.set_defaults(func=_site)


def main_cli(argv: Sequence[str] | None = None) -> int:
    if argv is not None:
        return _execute(argv)
    try:
        words = sys.argv[1:]
        if not words and all(
            stream and stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)
        ):
            words = ["start"]
        result = _execute(words)
        sys.stdout.flush()
        return result
    except BrokenPipeError:
        # A downstream reader such as head closed the pipe. Do not retry
        # the buffered write at interpreter shutdown.
        with suppress(BrokenPipeError):
            sys.stdout.close()
        return 1


def _execute(argv: Sequence[str]) -> int:
    parser = _parser()
    if argv and argv[0] == "help":
        parser.show_help(argv[1:])
        return 0
    args, unknown = parser.parse_known_args(
        argv, argparse.Namespace(config=None, debug=False, quiet=False, mem=None)
    )

    task = args.command_parser
    del args.command_parser
    if unknown:
        # Never echo the value of an unsupported flag (it may be a secret).
        flag = next((token for token in unknown if token.startswith("-")), None)
        detail = flag.split("=", 1)[0] if flag else " ".join(unknown)
        task.error(f"unrecognized arguments: {detail}")
    if not hasattr(args, "func"):
        task.print_help()
        return 0

    def prepare() -> None:
        if getattr(args, "needs_config", False):
            from PyPoE.support.settings import config

            config.load(args.config)

    # JSON escapes all control characters. Keep Colorama on stderr but send
    # the document to the original stream, without ANSI scans or per-chunk flushes.
    output = (
        redirect_stdout(sys.stdout) if getattr(args, "format", None) == "json" else nullcontext()
    )
    with colorama_text(), output, warnings.catch_warnings():
        if not args.debug and args.task in {"export", "gem", "update"}:
            from PyPoE.game.formats.translations import (
                DuplicateIdentifierWarning,
                PartialTagMatchWarning,
            )
            from PyPoE.wiki.poe2.skills import UntranslatedSkillStatWarning

            for category in (
                DuplicateIdentifierWarning,
                PartialTagMatchWarning,
                UntranslatedSkillStatWarning,
            ):
                warnings.simplefilter("ignore", category)
        return run(task, args, prepare)
