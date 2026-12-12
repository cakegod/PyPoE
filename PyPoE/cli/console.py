"""Keep progress and diagnostics separate from command results."""

import argparse
import os
import sys
import traceback
import warnings
from collections.abc import Callable, Generator
from contextlib import contextmanager
from enum import Enum
from typing import Literal, TextIO, overload

from colorama import Fore, Style

from PyPoE.support.exit_codes import ExitCode

__all__ = ["Msg", "OutputHook", "console", "run"]


class Msg(Enum):
    default = Style.RESET_ALL
    error = Style.BRIGHT + Fore.RED
    warning = Style.BRIGHT + Fore.YELLOW


#: Signature of :py:func:`warnings.showwarning`.
ShowWarning = Callable[[Warning | str, type[Warning], str, int, TextIO | None, str | None], None]

#: Signature of :py:func:`warnings.formatwarning`.
FormatWarning = Callable[[Warning | str, type[Warning], str, int, str | None], str]


class OutputHook:
    """Format Python warnings for callers that opt into a console hook."""

    def __init__(self, show_warning: ShowWarning) -> None:
        self._orig_show_warning = show_warning
        self._orig_format_warning: FormatWarning = warnings.formatwarning
        # The methods below match the stdlib hooks exactly. They are installed
        # with setattr because the hooks are declared as functions in typeshed
        # and ty rejects assigning any other function to such an attribute.
        formatter: FormatWarning = self.format_warning
        shower: ShowWarning = self.show_warning
        setattr(warnings, "formatwarning", formatter)  # noqa: B010 - hook signature is matched above.
        setattr(warnings, "showwarning", shower)  # noqa: B010 - hook signature is matched above.

    def format_warning(
        self: "OutputHook",
        message: Warning | str,
        category: type[Warning],
        filename: str,
        lineno: int,
        line: str | None = None,
    ) -> str:
        detail = f"{filename}:{lineno}: {category.__name__}: {message}\n"
        return console(detail, msg=Msg.warning, rtr=True)

    def show_warning(
        self: "OutputHook",
        message: Warning | str,
        category: type[Warning],
        filename: str,
        lineno: int,
        file: TextIO | None = None,
        line: str | None = None,
    ) -> None:
        self._orig_show_warning(message, category, filename, lineno, file, line)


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
        console("Interrupted.", msg=Msg.error, raw=True)
        return ExitCode.INTERRUPTED
    except BrokenPipeError:
        raise
    except Exception as exc:
        if args.debug:
            traceback.print_exc()
        else:
            console(_error_message(exc), msg=Msg.error)
        return ExitCode.FAILURE


@overload
def console(
    message: object,
    msg: Msg = Msg.default,
    rtr: Literal[False] = False,
    raw: bool = False,
) -> None: ...


@overload
def console(
    message: object,
    msg: Msg = Msg.default,
    rtr: Literal[True] = True,
    raw: bool = False,
) -> str: ...


def console(
    message: object, msg: Msg = Msg.default, rtr: bool = False, raw: bool = False
) -> str | None:
    """Write diagnostics to stderr, or return the formatted text with rtr=True."""
    formatted = str(message)
    if not raw and msg != Msg.default:
        label = "Warning:" if msg == Msg.warning else "Error:"
        if sys.stderr.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb":
            label = f"{msg.value}{label}{Style.RESET_ALL}"
        formatted = f"{label} {formatted}"
    if rtr:
        return formatted
    if not quiet or msg == Msg.error:
        print(formatted, file=sys.stderr, flush=True)
    return None
