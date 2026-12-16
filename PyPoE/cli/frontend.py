"""Resource-first command tree and shared console runner."""

import argparse
import sys
import warnings
from collections.abc import Sequence
from contextlib import nullcontext, redirect_stdout, suppress
from functools import partial
from pathlib import Path

from colorama import colorama_text

from PyPoE import __version__
from PyPoE.cli.arguments import (
    CommandParser,
    Completion,
    add_wiki_cache,
    add_wiki_reader,
    nonblank,
    output_directory,
)
from PyPoE.cli.console import run
from PyPoE.cli.data_paths import add_data_arguments, parse_patch
from PyPoE.cli.resources import DRAFT_EXAMPLES, RESOURCES
from PyPoE.game.source.builds import DEFAULT_BUILD


def _start(args: argparse.Namespace) -> int:
    from PyPoE.cli.guide import start

    return start(args)


def _parser(*, color: bool = True) -> CommandParser:
    from PyPoE.cli.commands import data, export
    from PyPoE.cli.commands.settings import add_config
    from PyPoE.cli.commands.terminal import add_tui
    from PyPoE.cli.commands.unique import add_unique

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
    commands = parser.commands(
        "task",
        groups={
            "Get started": ("start", "tui", "config"),
            "Find and export": tuple(RESOURCES),
            "Other exports": (
                *[kind for kind in export.SELECTORS if kind != "item"],
                "map",
                "module",
                "batch",
            ),
            "Game data": ("build", "schema"),
            "Wiki review and publishing": ("wiki", "site", "release"),
        },
    )
    start = commands.add_parser(
        "start",
        help="Make a wiki draft step by step",
        description="Choose a PoE 2 unique item, base item or gem. Save a local draft or print it. Nothing is published.",
        epilog='Examples:\n  pypoe start\n  pypoe start unique hail\n  pypoe start gem "Ice Nova"',
    )
    start.add_argument(
        "resource",
        nargs="?",
        choices=tuple(DRAFT_EXAMPLES),
        help="Skip the first question and start with this resource",
    )
    start.add_argument(
        "query", nargs="?", type=nonblank, metavar="TEXT", help="Name or part of a name"
    )
    add_data_arguments(start)
    start.set_defaults(func=_start)
    add_tui(commands)
    add_config(commands)
    add_unique(commands)
    for kind, resource in export.SELECTORS.items():
        summary = resource.help
        commands.add_parser(
            kind, help=summary, description=summary + ".", configure=partial(_local, kind)
        )
    for kind, summary in (
        ("table", "Look up table names or export DAT records"),
        ("map", "Maps, map series and atlas nodes (PoE 1)"),
        ("module", "Named wiki Lua modules"),
        ("batch", "Local PoE 2 release export suite"),
    ):
        commands.add_parser(
            kind, help=summary, description=summary + ".", configure=partial(_local, kind)
        )
    commands.add_parser(
        "gem",
        configure=_gems,
        help="Find, export, package or check PoE 2 gems",
        description=f"Use a local PoE 2 build. To download the default build:\n  pypoe build download --patch {DEFAULT_BUILD.value}",
        epilog='Examples:\n  pypoe gem find ice\n  pypoe gem export "Ice Nova"\n  pypoe gem inspect "Ice Nova"\n  pypoe gem check --format json -o audit.json',
    )
    data.add_build(commands)
    data.add_schema(commands)
    commands.add_parser(
        "wiki",
        configure=_wiki,
        help="Review item pages and artwork, audit pages or manage a publishing login",
        description="Only apply and upload-assets write to PoE2Wiki. Both require a separate preview.",
        epilog='Examples:\n  pypoe wiki preview --live --save-plan edits.json "Crude Bow"\n  pypoe wiki audit --live --output-dir audit',
    )
    commands.add_parser(
        "site",
        configure=_site,
        help="Export the wiki modules, templates and CSS",
        description="Save local copies of the PoE2Wiki modules, templates and CSS.",
        epilog="Example:\n  pypoe site export --output-dir readers",
    )
    commands.add_parser(
        "release",
        configure=_release,
        help="Compare a build or publish a fresh, scoped comparison",
        description="Preview writes local reports. Publish performs a new live comparison and can edit pages. Preview reports are not approval files.",
        epilog="Examples:\n  pypoe release preview --live --topic gem\n  pypoe release preview --wiki-snapshot pages.jsonl.gz --topic todo",
    )
    return parser


def _local(kind: str, resource: CommandParser) -> None:
    from PyPoE.cli.commands.data import add_find
    from PyPoE.cli.commands.export import add_export

    actions = resource.commands("action")
    if kind in {"item", "table"}:
        add_find(actions, kind)
    add_export(actions, kind)
    resource.epilog = "Show options and examples:\n" + "\n".join(
        f"  {command.prog} --help" for command in actions.choices.values()
    )


def _gem_check(task: CommandParser) -> None:
    from PyPoE.cli.commands.gem_audit import add_arguments

    add_arguments(task)


def _gem_export(task: CommandParser, *, package: bool) -> None:
    from PyPoE.cli.commands.gem_package import add_arguments

    add_arguments(task, package=package)


def _gems(gem: CommandParser) -> None:
    from PyPoE.cli.commands import gem_review
    from PyPoE.cli.commands.data import add_find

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
            gem_review.add_arguments,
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
        if name != "check":
            selection = task.add_mutually_exclusive_group(required=True)
            selection.add_argument(
                "gem", nargs="?", metavar="NAME", help="One exact gem name (quote spaces)"
            )
            selection.add_argument(
                "--id", dest="gem_id", metavar="ID", help="Exact base metadata ID"
            )
            if name == "export":
                selection.add_argument(
                    "--all",
                    action="store_true",
                    help="Save all gem drafts and checks in --output-dir",
                )
        add_data_arguments(task)


def _validate_gem(task: CommandParser, args: argparse.Namespace) -> None:
    if args.action == "find":
        return
    if args.action == "check":
        if args.fail_on_change and args.baseline is None:
            task.error("--fail-on-change requires --baseline")
        return
    if args.action == "export":
        if args.all:
            if not args.output_dir or args.effect:
                task.error("Use --all with --output-dir DIR and no --effect.")
            return
        if args.output_dir:
            task.error("--output-dir requires --all. For one gem, use -o FILE.")
    if args.action == "inspect" and args.base_revision is not None:
        if args.article is None:
            task.error("--base-revision requires --article")
        if args.base_revision <= 0:
            task.error("--base-revision must be positive")
    from PyPoE.cli.contract import gem_selector

    try:
        args.gem = gem_selector(args.gem, args.gem_id)
    except ValueError as exc:
        task.error(str(exc))


def _update(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.wiki_update import update

    return update(args)


def _audit(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.publishing.audit import audit_command

    return audit_command(args)


def _login(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.wiki_update import manage_login

    return manage_login(args.forget)


def _assets(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.wiki_assets import preview, upload

    return upload(args) if args.action == "upload-assets" else preview(args)


def _wiki(wiki: CommandParser) -> None:
    actions = wiki.commands("action")
    login = actions.add_parser(
        "login",
        help="Manage the CLI publishing login",
        description="Verify a PoE2Wiki Bot Password and save it in the OS keyring for interactive publishing. This login is separate from the TUI wiki account.",
    )
    login.add_argument("--forget", action="store_true", help="Delete the saved publishing login")
    login.set_defaults(func=_login, live=True)
    preview = actions.add_parser(
        "preview",
        help="Compare existing Item articles without editing",
        description="Read live wiki pages and compare with local game data. Save a plan only when requested.",
        epilog='Example:\n  pypoe wiki preview --live --save-plan edits.json "Crude Bow"',
    )
    preview.add_argument("--live", action="store_true", required=True, help="Read the live wiki")
    add_wiki_reader(preview)
    preview.add_argument("pages", nargs="+", metavar="PAGE", help="Existing wiki page titles")
    preview.add_argument(
        "--patch",
        type=parse_patch,
        default=DEFAULT_BUILD,
        metavar="BUILD",
        help=f"Local PoE 2 build (default: {DEFAULT_BUILD.value})",
    )
    preview.add_argument(
        "--field", action="append", metavar="NAME", help="Select an Item field (repeatable)"
    )
    preview.add_argument(
        "--save-plan", dest="output", type=Path, metavar="FILE", help="Save a new review plan"
    )
    preview.add_argument(
        "--assets-dir",
        type=output_directory,
        metavar="DIR",
        help="Also check artwork and save a separate file plan",
    )
    assets = actions.add_parser(
        "assets",
        help="Check artwork online and prepare local PNGs",
        description="Check wiki page titles, local drafts or PNG mappings against PoE2Wiki. Save a local review folder without uploading anything.",
        epilog='Example:\n  pypoe wiki assets --live --allow-download --output-dir art "Morukoa Vault Key"',
    )
    assets.add_argument(
        "--live", action="store_true", required=True, help="Read file metadata on PoE2Wiki"
    )
    add_wiki_reader(assets)
    add_data_arguments(assets)
    assets.add_argument("pages", nargs="*", metavar="PAGE", help="Existing wiki article titles")
    assets.add_argument(
        "--draft",
        action="append",
        type=Path,
        default=[],
        metavar="PATH",
        help="Read .wiki drafts, a directory or an unheld .jsonl batch (repeatable)",
    )
    assets.add_argument(
        "--mapping",
        action="append",
        type=Path,
        default=[],
        metavar="JSON",
        help="Map any wiki PNG filename to a client DDS path (repeatable)",
    )
    assets.add_argument(
        "--output-dir",
        type=output_directory,
        required=True,
        metavar="DIR",
        help="Save a new review folder",
    )
    for cmd in (preview, assets):
        cmd.add_argument(
            "--allow-download",
            action="store_true",
            help="Download missing artwork bundles from the matching game CDN",
        )
        cmd.add_argument(
            "--check-existing",
            action="store_true",
            help="Compare PNG bytes of existing files without replacing them",
        )
    assets.set_defaults(func=_assets)
    upload = actions.add_parser(
        "upload-assets",
        help="Upload reviewed missing PNGs",
        description="Upload selected missing PNGs from a wiki assets review folder to PoE2Wiki. Existing files are never replaced.",
    )
    upload.add_argument("folder", type=Path, metavar="DIR", help="Reviewed asset preview folder")
    choice = upload.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "--file",
        action="append",
        default=[],
        metavar="NAME",
        help="Select a missing filename from the plan (repeatable)",
    )
    choice.add_argument(
        "--all-missing", action="store_true", help="Select all missing PNGs from this review folder"
    )
    upload.add_argument(
        "--no-input", action="store_true", help="Require credentials from the environment"
    )
    upload.set_defaults(func=_assets, live=True)
    preview.set_defaults(func=_update, plan=None)
    apply = actions.add_parser(
        "apply",
        help="Apply a reviewed item plan to the live wiki",
        description="Recheck the original revisions before signing in. Release reports are not item plans.",
    )
    apply.add_argument(
        "plan", type=Path, metavar="FILE", help="Reviewed plan from wiki preview --save-plan"
    )
    apply.add_argument(
        "--no-input", action="store_true", help="Require credentials from the environment"
    )
    apply.set_defaults(func=_update, live=True)
    audit = actions.add_parser(
        "audit",
        help="Find missing fields, requested pages and editor notes",
        description="Read live wiki content or a saved snapshot. No game installation required.",
        epilog="Example:\n  pypoe wiki audit --live --output-dir audit",
    )
    source = audit.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true", help="Read the live wiki")
    source.add_argument(
        "--wiki-snapshot",
        dest="snapshot",
        type=Path,
        metavar="FILE",
        help="Read pages.jsonl.gz offline",
    )
    audit.add_argument(
        "--output-dir",
        dest="output",
        type=output_directory,
        default=Path("poe2wiki-audit"),
        metavar="DIR",
        help="Empty report directory (default: %(default)s)",
    )
    add_wiki_reader(audit)
    add_wiki_cache(audit)
    audit.set_defaults(func=_audit)


def _site(site: CommandParser) -> None:
    task = site.commands("action").add_parser(
        "export",
        help="Extract the reader kit in install order",
        description="Save the PoE2Wiki reader kit. Never publishes.",
        epilog="Example:\n  pypoe site export --output-dir site",
    )
    task.add_argument(
        "--output-dir",
        dest="output",
        type=output_directory,
        default=Path("poe2wiki-site"),
        metavar="DIR",
        help="Empty destination directory (default: %(default)s)",
    )
    task.add_argument(
        "--live", action="store_true", help="Include diffs against live wiki revisions"
    )
    task.set_defaults(func=_export_site)


def _export_site(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.site import site_command

    return site_command(args)


def _release(resource: CommandParser) -> None:
    actions = resource.commands("action")
    actions.add_parser(
        "preview",
        configure=partial(_configure_release, publish=False),
        help="Compare pages with an offline copy or the live wiki",
        description="Compare a local PoE 2 build with PoE2Wiki. Live article checks include missing artwork where supported. Save a local report without editing pages or uploading files.",
        epilog="Example:\n  pypoe release preview --live --topic gem",
    )
    actions.add_parser(
        "publish",
        configure=partial(_configure_release, publish=True),
        help="Compare again and submit eligible live edits",
        description="Recheck the selected articles. Reviewed PNG uploads count toward --limit and are verified before article edits. Requires a build and explicit scope.",
    )


def _configure_release(task: CommandParser, *, publish: bool) -> None:
    from PyPoE.cli.commands.wiki_release import add_arguments

    add_arguments(task, publish=publish)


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
        argv, argparse.Namespace(config=None, debug=False, quiet=False, offline=False, mem=None)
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

    if args.offline and (
        getattr(args, "live", False)
        or getattr(args, "allow_download", False)
        or getattr(args, "upstream", False)
        or (args.task == "schema" and "://" in (args.source or ""))
    ):
        task.error("This operation needs network access and cannot run with --offline.")
    if (
        getattr(args, "game", None) == 1
        and getattr(args, "data_dir", None)
        and getattr(args, "patch", None)
    ):
        task.error("For PoE 1, use --patch or --data-dir, not both.")
    if (
        args.task in {"item", "mod", "passive", "area", "module"}
        and args.action == "export"
        and args.game == 1
        and args.language is not None
    ):
        task.error(f"--language for {args.task} export is PoE 2 only. For PoE 1 use --config FILE.")
    if args.task == "gem":
        _validate_gem(task, args)

    def prepare() -> None:
        explicit_source = (
            args.config is None
            and getattr(args, "data_dir", None)
            and getattr(args, "language", None)
        )
        if getattr(args, "needs_config", False) and not explicit_source:
            from PyPoE.support.settings import config

            config.load(args.config)

    # JSON escapes all control characters. Keep Colorama on stderr but send
    # the document to the original stream, without ANSI scans or per-chunk flushes.
    output = (
        redirect_stdout(sys.stdout) if getattr(args, "format", None) == "json" else nullcontext()
    )
    with colorama_text(), output, warnings.catch_warnings():
        if not args.debug and (
            getattr(args, "action", None) == "export" or args.task in {"gem", "wiki", "release"}
        ):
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
