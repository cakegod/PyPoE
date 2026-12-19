"""Run a CLI command with resource limits and a consistent exit status."""

import argparse
import struct
import sys
import traceback
import warnings
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import cast

from pypoe.cli.arguments import UsageError
from pypoe.game.storage.common import ParserError
from pypoe.support import diagnostics
from pypoe.support.diagnostics import Msg, console
from pypoe.support.exit_codes import ExitCode
from pypoe.support.names import NoNameMatches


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
    if isinstance(exc, OSError):
        filename = cast("str | None", exc.filename)
        strerror = exc.strerror
        if filename and strerror:
            return f"{strerror}: {filename}"
    if isinstance(exc, (ValueError, OSError, RuntimeError, argparse.ArgumentTypeError)) and str(
        exc
    ):
        return str(exc)
    return f"{type(exc).__name__}: {exc}\nRun with --debug for a traceback."


def _dispatch(
    parser: argparse.ArgumentParser, args: argparse.Namespace, prepare: Callable[[], None]
) -> int:
    quiet = cast("bool", getattr(args, "quiet", False))
    mem = cast("int | None", getattr(args, "mem", None))
    func = cast("Callable[[argparse.Namespace], int | None]", args.func)
    with diagnostics.quiet_mode(quiet), _memory_limit(parser, mem):
        if diagnostics.quiet:
            warnings.simplefilter("ignore")
        prepare()
        code = func(args)
        if code is None:
            return ExitCode.SUCCESS
        return ExitCode.FAILURE if code < 0 else code


def run(
    parser: argparse.ArgumentParser, args: argparse.Namespace, prepare: Callable[[], None]
) -> int:
    """Run a parsed command with predictable exit status and diagnostics.

    Returns:
        The computed value.

    Raises:
        BrokenPipeError: Raised when the operation cannot complete.
    """
    quiet = cast("bool", getattr(args, "quiet", False))
    debug = cast("bool", getattr(args, "debug", False))
    action = cast("str | None", getattr(args, "action", None))
    try:
        return _dispatch(parser, args, prepare)
    except NoNameMatches as exc:
        # Keep a pipe empty and successful. A person looking at a terminal
        # needs feedback distinguishing a completed search from a silent failure.
        if action != "find":
            console(exc, msg=Msg.error)
            return ExitCode.FAILURE
        if not quiet and sys.stdout.isatty() and sys.stderr.isatty():
            console(exc)
        return ExitCode.SUCCESS
    except UsageError as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr, flush=True)
        return ExitCode.INTERRUPTED
    except BrokenPipeError:
        raise
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        MemoryError,
        ImportError,
        argparse.ArgumentTypeError,
        LookupError,
        ParserError,
        struct.error,
    ) as exc:
        if debug:
            traceback.print_exc()
        else:
            console(_error_message(exc), msg=Msg.error)
        return ExitCode.FAILURE
