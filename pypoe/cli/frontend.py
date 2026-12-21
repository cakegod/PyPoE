"""Resource-first command tree and shared console runner."""

import argparse
import sys
import warnings
from contextlib import nullcontext, redirect_stdout, suppress
from functools import partial
from typing import Protocol, cast
lazy from collections.abc import Sequence
lazy from pathlib import Path

from colorama import colorama_text

from pypoe.cli.commands import command_tree
from pypoe.cli.commands.terminal import launch
from pypoe.cli.console import run
from pypoe.export.catalog import RESOURCES as CATALOG
lazy from pypoe.cli.arguments import CommandParser
lazy from pypoe.game.formats.identity import Language
lazy from pypoe.game.source.builds import PatchVersion


def _start(args: argparse.Namespace) -> int:
    from pypoe.cli.guide import start

    return start(args, main_cli)


_parser = partial(command_tree, launch=launch, guide=_start)


class _FrontendArgs(Protocol):
    task: str
    action: str | None
    command_parser: CommandParser
    config: Path | None
    debug: bool
    quiet: bool
    offline: bool
    mem: int | None
    format: str | None
    live: bool
    allow_download: bool
    upstream: bool
    source: str | None
    forget: bool
    game: int | None
    data_dir: str | None
    patch: PatchVersion | None
    language: Language | None
    needs_config: bool
    fail_on_change: bool
    baseline: Path | None
    all: bool
    output_dir: Path | None
    effect: str | None
    base_revision: int | None
    article: Path | None
    gem: str | None
    gem_id: str | None


def _validate_gem_export(task: CommandParser, args: _FrontendArgs) -> None:
    if args.all:
        if bool(not bool(args.output_dir) or args.effect):
            task.error("Use --all with --output-dir DIR and no --effect.")
        return
    if bool(args.output_dir):
        task.error("--output-dir requires --all. For one gem, use -o FILE.")


def _validate_gem_inspect(task: CommandParser, args: _FrontendArgs) -> None:
    if args.base_revision is None:
        return
    if args.article is None:
        task.error("--base-revision requires --article")
    if args.base_revision <= 0:
        task.error("--base-revision must be positive")


def _validate_gem(task: CommandParser, args: _FrontendArgs) -> None:
    if args.action == "find":
        return
    if args.action == "check":
        if args.fail_on_change and args.baseline is None:
            task.error("--fail-on-change requires --baseline")
        return
    if args.action == "export":
        _validate_gem_export(task, args)
        if args.all:
            return
    if args.action == "inspect":
        _validate_gem_inspect(task, args)
    from pypoe.wiki.contract import selector

    try:
        args.gem = selector("gem", args.gem, args.gem_id)
    except ValueError as exc:
        task.error(str(exc))


def _run_default() -> int:
    words = sys.argv[1:]
    if not bool(words) and all(
        bool(stream) and stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)
    ):
        words = ["start"]
    result = _execute(words)
    flushed = sys.stdout.flush()
    if flushed is not None:
        raise OSError("Unexpected stdout flush result")
    return result


def main_cli(argv: Sequence[str] | None = None) -> int:
    if argv is not None:
        return _execute(argv)
    try:
        return _run_default()
    except BrokenPipeError:
        # A downstream reader such as head closed the pipe. Do not retry
        # the buffered write at interpreter shutdown.
        with suppress(BrokenPipeError):
            closed = sys.stdout.close()
            if closed is not None:
                raise OSError("Unexpected stdout close result") from None
        return 1


def _validate_task(task: CommandParser, args: _FrontendArgs) -> None:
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
    if bool(
        args.task != "wiki"
        and getattr(args, "game", None) == 1
        and bool(getattr(args, "data_dir", None))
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


def _execute(argv: Sequence[str]) -> int:
    parser = _parser()
    if bool(argv) and argv[0] == "help":
        parser.show_help(argv[1:])
        return 0
    args, unknown = parser.parse_known_args(
        argv, argparse.Namespace(config=None, debug=False, quiet=False, offline=False, mem=None)
    )

    typed = cast(
        "_FrontendArgs", cast("object", args)
    )  # cast: argparse adds command-specific fields dynamically.
    task = typed.command_parser
    attributes = cast("dict[str, object]", vars(args))
    del attributes["command_parser"]
    if bool(unknown):
        # Never echo the value of an unsupported flag (it may be a secret).
        flag = next((token for token in unknown if token.startswith("-")), None)
        detail = flag.split("=", 1)[0] if bool(flag) else " ".join(unknown)
        task.error(f"unrecognized arguments: {detail}")
    if not hasattr(args, "func"):
        task.print_help()
        return 0

    _validate_task(task, typed)
    if typed.task == "gem":
        _validate_gem(task, typed)

    def prepare() -> None:
        explicit_source = (
            typed.config is None
            and getattr(typed, "data_dir", None)
            and getattr(typed, "language", None)
        )
        if getattr(typed, "needs_config", False) and not bool(explicit_source):
            from pypoe.support.settings import config

            config.load(typed.config)

    # JSON escapes all control characters. Keep Colorama on stderr but send
    # the document to the original stream, without ANSI scans or per-chunk flushes.
    output = (
        redirect_stdout(sys.stdout) if getattr(typed, "format", None) == "json" else nullcontext()
    )
    with colorama_text(), output, warnings.catch_warnings():
        if not typed.debug and (
            getattr(typed, "action", None) == "export" or typed.task in {"gem", "wiki"}
        ):
            from pypoe.game.formats.translations import (
                DuplicateIdentifierWarning,
                PartialTagMatchWarning,
            )
            from pypoe.wiki.poe2.skills import UntranslatedSkillStatWarning

            for category in (
                DuplicateIdentifierWarning,
                PartialTagMatchWarning,
                UntranslatedSkillStatWarning,
            ):
                warnings.simplefilter("ignore", category)
        return run(task, args, prepare)
