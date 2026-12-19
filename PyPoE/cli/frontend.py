"""Resource-first command tree and shared console runner."""

import argparse
import sys
import warnings
from collections.abc import Sequence
from contextlib import nullcontext, redirect_stdout, suppress
from functools import partial

from colorama import colorama_text

from PyPoE.cli.arguments import CommandParser
from PyPoE.cli.commands import command_tree
from PyPoE.cli.commands.terminal import launch
from PyPoE.cli.console import run
from PyPoE.export.catalog import RESOURCES as CATALOG


def _start(args: argparse.Namespace) -> int:
    from PyPoE.cli.guide import start

    return start(args, main_cli)


_parser = partial(command_tree, launch=launch, guide=_start)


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
    from PyPoE.cli.contract import selector

    try:
        args.gem = selector("gem", args.gem, args.gem_id)
    except ValueError as exc:
        task.error(str(exc))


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
        flushed = sys.stdout.flush()
        if flushed is not None:
            msg = "Unexpected stdout flush result"
            raise OSError(msg)
        return result
    except BrokenPipeError:
        # A downstream reader such as head closed the pipe. Do not retry
        # the buffered write at interpreter shutdown.
        with suppress(BrokenPipeError):
            closed = sys.stdout.close()
            if closed is not None:
                msg = "Unexpected stdout close result"
                raise OSError(msg) from None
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

    needs_network = (
        getattr(args, "live", False)
        or getattr(args, "allow_download", False)
        or getattr(args, "upstream", False)
        or (args.task == "schema" and "://" in (args.source or ""))
        or (
            args.task == "wiki"
            and getattr(args, "action", None) == "login"
            and not getattr(args, "forget", False)
        )
    )
    if args.offline and needs_network:
        task.error("This operation needs network access and cannot run with --offline.")
    if (
        args.task != "wiki"
        and getattr(args, "game", None) == 1
        and getattr(args, "data_dir", None)
        and getattr(args, "patch", None)
    ):
        task.error("For PoE 1, use --patch or --data-dir, not both.")
    if (
        args.task in CATALOG
        and CATALOG[args.task].language
        and args.action == "export"
        and getattr(args, "game", None) == 1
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
            getattr(args, "action", None) == "export" or args.task in {"gem", "wiki"}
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
