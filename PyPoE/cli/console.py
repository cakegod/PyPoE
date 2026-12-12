"""Keep progress and diagnostics separate from command results."""

import argparse
import os
import sys
import traceback
import warnings
from collections.abc import Callable, Generator
from contextlib import contextmanager
from enum import Enum

from colorama import Fore, Style

from PyPoE.support.exit_codes import ExitCode

__all__ = ["Msg", "console", "run"]


class Msg(Enum):
    default = Style.RESET_ALL
    error = Style.BRIGHT + Fore.RED
    warning = Style.BRIGHT + Fore.YELLOW


quiet: bool = False


@contextmanager
def quiet_mode(enabled: bool = True) -> Generator[bool, None, None]:
    """Temporarily silence progress messages and yield the previous setting."""
    global quiet
    previous, quiet = quiet, enabled
    try:
        yield previous
    finally:
        quiet = previous


@contextmanager
def _memory_limit(parser: argparse.ArgumentParser, mib: int | None) -> Generator[None]:
    if mib is None:
        yield
        return
    if mib <= 0 or sys.platform != "linux":
        parser.error("--mem expects a positive limit in MiB and is Linux-only")
    import resource

    previous = resource.getrlimit(resource.RLIMIT_AS)
    limit = mib * 1024 * 1024
    if previous[1] != resource.RLIM_INFINITY and limit > previous[1]:
        parser.error("--mem exceeds the system memory limit")
    resource.setrlimit(resource.RLIMIT_AS, (limit, previous[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_AS, previous)


def _error_message(exc: Exception) -> str:
    if isinstance(exc, MemoryError):
        return "Out of memory. Select fewer records or increase the memory limit."
    if isinstance(exc, OSError) and exc.filename and exc.strerror:
        return f"{exc.strerror}: {exc.filename}"
    if isinstance(exc, (ValueError, OSError, RuntimeError, argparse.ArgumentTypeError)) and str(
        exc
    ):
        return str(exc)
    return f"{type(exc).__name__}: {exc}\nRun with --debug for a traceback."


def run(
    parser: argparse.ArgumentParser, args: argparse.Namespace, prepare: Callable[[], None]
) -> int:
    """Run a parsed command with predictable exit status and diagnostics."""
    try:
        with quiet_mode(args.quiet), _memory_limit(parser, args.mem):
            if quiet:
                warnings.simplefilter("ignore")
            prepare()
            code = args.func(args)
            if code is None:
                return ExitCode.SUCCESS
            return ExitCode.FAILURE if code < 0 else code
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr, flush=True)
        return ExitCode.INTERRUPTED
    except BrokenPipeError:
        raise
    except Exception as exc:
        if args.debug:
            traceback.print_exc()
        else:
            console(_error_message(exc), msg=Msg.error)
        return ExitCode.FAILURE


def console(message: object, msg: Msg = Msg.default) -> None:
    """Write progress and diagnostics to stderr. Errors always reach the editor."""
    if quiet and msg != Msg.error:
        return
    if msg != Msg.default:
        label = "Warning:" if msg == Msg.warning else "Error:"
        if sys.stderr.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb":
            label = f"{msg.value}{label}{Style.RESET_ALL}"
        message = f"{label} {message}"
    print(message, file=sys.stderr, flush=True)
