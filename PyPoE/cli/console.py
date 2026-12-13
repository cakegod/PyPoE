"""Run a CLI command with resource limits and a consistent exit status."""

import argparse
import sys
import traceback
import warnings
from collections.abc import Callable, Generator
from contextlib import contextmanager

from PyPoE.cli.arguments import UsageError
from PyPoE.support import diagnostics
from PyPoE.support.diagnostics import Msg, console
from PyPoE.support.exit_codes import ExitCode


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
        with diagnostics.quiet_mode(args.quiet), _memory_limit(parser, args.mem):
            if diagnostics.quiet:
                warnings.simplefilter("ignore")
            prepare()
            code = args.func(args)
            if code is None:
                return ExitCode.SUCCESS
            return ExitCode.FAILURE if code < 0 else code
    except UsageError as exc:
        parser.error(str(exc))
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
