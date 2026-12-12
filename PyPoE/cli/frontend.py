"""The PyPoE command line: one parser, organized by task."""

import argparse
import re
import sys
import warnings
from collections.abc import Sequence
from difflib import get_close_matches
from pathlib import Path
from typing import NoReturn

from colorama import colorama_text

from PyPoE import __version__
from PyPoE.cli.console import run
from PyPoE.cli.data_paths import DEFAULT_BUILD, DEFAULT_CACHE_POE2, PatchVersion


class CommandParser(argparse.ArgumentParser):
    def __init__(
        self,
        *,
        prog: str | None = None,
        description: str | None = None,
        epilog: str | None = None,
        color: bool = True,
    ) -> None:
        super().__init__(
            prog=prog,
            description=description,
            epilog=epilog,
            allow_abbrev=False,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        # Python 3.14+ propagates this option to each subparser.
        if sys.version_info >= (3, 14):
            self.color = color
            self.suggest_on_error = False

        self.set_defaults(command_parser=self)

        # Global flags work anywhere, but only the home screen lists them.
        def general(text: str) -> str:
            return text if self.prog == "pypoe" else argparse.SUPPRESS

        options = self.add_argument_group("general options")
        options.add_argument(
            "--config",
            default=argparse.SUPPRESS,
            type=Path,
            help=general("Use a different settings file"),
        )
        options.add_argument(
            "--debug",
            default=argparse.SUPPRESS,
            action="store_true",
            help=general("Show detailed data diagnostics and tracebacks"),
        )
        options.add_argument(
            "-q",
            "--quiet",
            default=argparse.SUPPRESS,
            action="store_true",
            help=general("Hide progress messages"),
        )
        options.add_argument(
            "--mem",
            default=argparse.SUPPRESS,
            type=int,
            metavar="MIB",
            help=general("Memory limit (Linux only)"),
        )

    def error(self, message: str) -> NoReturn:
        hint = f"Try: {self.prog} --help"
        if match := re.search(r"argument COMMAND: invalid choice: '([^']+)'", message):
            value = match[1]
            moved = {"gem": "export", "gem-audit": "check", "source": "inspect"}
            choices = next(
                a.choices for a in self._actions if isinstance(a, argparse._SubParsersAction)
            )
            message = f"invalid choice: {value!r}"
            if self.prog == "pypoe export" and value in moved:
                hint = f"Use: pypoe gem {moved[value]}"
            elif self.prog == "pypoe update" and not get_close_matches(value, choices, n=1):
                hint = 'Use: pypoe update preview "PAGE" -o edits.json'
            elif near := get_close_matches(value, choices, n=1):
                hint = f"Did you mean '{self.prog} {near[0]}'?"
        elif match := re.search(r"argument [^:]+: invalid choice: '([^']+)'", message):
            value = match[1]
            for action in self._actions:
                label = (
                    action.option_strings[-1]
                    if action.option_strings
                    else action.metavar or action.dest
                )
                if action.choices and message.startswith(f"argument {label}:"):
                    if near := get_close_matches(value, [str(c) for c in action.choices], n=1):
                        message = f"invalid {label}: {value!r}"
                        hint = f"Did you mean '{near[0]}'?"
                    break
        elif match := re.search(r"unrecognized arguments: (--[\w-]+)", message):
            if near := get_close_matches(match[1], self._option_string_actions, n=1, cutoff=0.7):
                hint = f"Did you mean '{near[0]}'?"
        self.exit(2, f"{self.prog}: {message}\n{hint}\n")

    def commands(self) -> argparse._SubParsersAction:
        tasks = self.add_subparsers(title="commands", metavar="COMMAND")
        self._action_groups.insert(0, self._action_groups.pop())
        return tasks


def _update(args: argparse.Namespace) -> int:
    from PyPoE.cli.wiki_update import update

    return update(args)


def _site(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.site import site_command

    return site_command(args)


def _parser() -> CommandParser:
    from PyPoE.cli import gem_audit, gem_package, gem_review, wiki_release
    from PyPoE.cli.commands import ConfigHandler
    from PyPoE.cli.configuration import ConfigKey
    from PyPoE.cli.data_commands import add_data_commands
    from PyPoE.cli.export import add_exports
    from PyPoE.cli.export_config import OPTIONS, config
    from PyPoE.wiki.poe2.audit import audit_command

    parser = CommandParser(
        prog="pypoe",
        description="PyPoE  ·  Read game data, build wiki pages and review edits.",
        epilog=(
            "Start here\n"
            "  pypoe export unique Widowhail     Try it offline, no setup\n"
            f"  pypoe data download               Cache PoE 2 build {DEFAULT_BUILD.value}\n"
            "  pypoe export table ItemClasses    Read client data as JSON\n"
            '  pypoe gem export "Ice Nova"       Print an infobox\n'
            "  pypoe update run                 Preview the full wiki release\n"
            '  pypoe update preview "Short Bow"  Review an article without editing\n'
            "  pypoe settings                    See active settings\n\n"
            "Run pypoe COMMAND --help for examples and options."
        ),
    )
    parser.add_argument("--version", action="version", version=f"PyPoE {__version__}")
    commands = parser.commands()
    gem = commands.add_parser(
        "gem",
        help="Check, inspect or export PoE 2 gems",
        description=f"PoE 2 gems  ·  Client build {DEFAULT_BUILD.value} by default. No wiki edits.",
        epilog='Examples:\n  pypoe gem check -o audit.json\n  pypoe gem inspect "Ice Nova"\n  pypoe gem export "Ice Nova" -o ice-nova',
    )
    tasks = gem.commands()
    for name, handler, help_text, example in (
        ("check", gem_audit, "Check every gem against the game data", "check -o audit.json"),
        ("inspect", gem_review, "Read raw game records as JSON", 'inspect "Ice Nova"'),
        (
            "export",
            gem_package,
            "Print an infobox or save it with artwork",
            'export "Ice Nova" -o ice-nova',
        ),
    ):
        task = tasks.add_parser(
            name, help=help_text, description=help_text, epilog=f"Example:\n  pypoe gem {example}"
        )
        handler.add_arguments(task)
        task.add_argument(
            "--patch",
            type=PatchVersion.parse,
            default=DEFAULT_BUILD,
            metavar="BUILD",
            help=f"Exact client build (default: {DEFAULT_BUILD.value})",
        )
        task.add_argument(
            "--data-dir", metavar="DIR", help="Read a local client instead of the build cache"
        )
    update = commands.add_parser(
        "update",
        help="Plan and publish PoE2Wiki updates",
        description="Run a full release or review individual edits. Writes require run --publish or publish FILE.",
        epilog='Examples:\n  pypoe update run --only gems\n  pypoe update run --publish --create\n  pypoe update preview "Short Bow" -o edits.json\n  pypoe update publish edits.json',
    )
    actions = update.commands()
    audit = actions.add_parser(
        "audit",
        help="Inventory missing wiki fields, requested pages and editor TODOs",
        description="Read live wiki content or a saved snapshot without a login or game installation.",
        epilog="Example:\n  pypoe update audit -o audit",
    )
    audit.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("poe2wiki-audit"),
        metavar="DIR",
        help="Empty report directory",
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
    audit.set_defaults(func=audit_command)
    wiki_release.add_arguments(
        actions.add_parser(
            "run",
            help="Compare a build with the wiki and prepare or apply a release",
            description="Download game data, reconcile wiki pages, and report missing content. Preview by default.",
            epilog="Examples:\n  pypoe update run --only gems\n  pypoe update run --publish --limit 5\n  pypoe update run --publish --create",
        )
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
        type=Path,
        default=Path("poe2wiki-site"),
        metavar="DIR",
        help="Empty destination directory (default: poe2wiki-site)",
    )
    site.add_argument(
        "--check", action="store_true", help="Include diffs against live wiki revisions"
    )
    site.set_defaults(func=_site)
    preview = actions.add_parser(
        "preview",
        help="Show a diff without logging in",
        description="Compare existing articles with the client. Never publishes.",
        epilog='Example:\n  pypoe update preview "Short Bow" -o edits.json',
    )
    preview.add_argument("pages", nargs="+", metavar="PAGE", help="Existing wiki page titles")
    preview.add_argument(
        "--patch",
        type=PatchVersion.parse,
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
        help="Save a plan for review and later publication",
    )
    preview.set_defaults(func=_update, plan=None)
    publish = actions.add_parser(
        "publish",
        help="Publish a reviewed plan",
        description="Writes to PoE2Wiki. Checks original revisions before login.",
        epilog="Example:\n  pypoe update publish edits.json",
    )
    publish.add_argument(
        "plan", type=Path, metavar="FILE", help="Reviewed plan from update preview -o FILE"
    )
    publish.add_argument(
        "--no-input", action="store_true", help="Require credentials from the environment"
    )
    publish.set_defaults(func=_update)
    add_exports(commands)
    data = commands.add_parser(
        "data",
        help="Download game data, find tables, or generate schemas",
        epilog="Examples:\n  pypoe data download\n  pypoe data tables Item\n  pypoe data schema schema.json -o generated.py",
    )
    add_data_commands(data.commands())
    settings = {
        key: doc
        for key, (_, doc) in OPTIONS.items()
        if key not in {ConfigKey.OUT_DIR, ConfigKey.TEMP_DIR}
    }
    ConfigHandler(commands, config, settings)
    return parser


def main_cli(argv: Sequence[str] | None = None) -> int:
    from PyPoE.cli.export_config import load_config, setup_config

    parser = _parser()
    args, unknown = parser.parse_known_args(
        argv, argparse.Namespace(config=None, debug=False, quiet=False, mem=None)
    )

    task = args.command_parser
    del args.command_parser
    if unknown:
        task.error(f"unrecognized arguments: {' '.join(unknown)}")
    if not hasattr(args, "func"):
        task.print_help()
        return 0

    def prepare() -> None:
        if getattr(args, "needs_config", False):
            load_config(args.config)
            setup_config()

    args.output_only = True  # Leave stdout for requested output; send progress to stderr.
    with colorama_text(), warnings.catch_warnings():
        if not args.debug:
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
