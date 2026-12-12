"""CLI Core

CLI core utility classes and functions.

TODO-List
===============================================================================

- Virtual Terminal?
- console output formatting/linebreaks

Classes
-------------------------------------------------------------------------------

.. autoclass:: Msg

.. autoclass:: OutputHook

Functions
-------------------------------------------------------------------------------

.. autofunction:: run

.. autofunction:: console
"""

import argparse
import sys
import traceback
import warnings
from collections.abc import Callable, Generator
from contextlib import contextmanager
from enum import Enum
from time import strftime
from typing import Literal, TextIO, overload

from colorama import Fore, Style

from PyPoE.cli.configuration import ConfigError, SetupError
from PyPoE.support.exit_codes import ExitCode

__all__ = ["Msg", "OutputHook", "console", "run"]


class Msg(Enum):
    """
    Used for :py:func`console` function.

    Parameters
    ----------
    default
        default
    warning
        yellow warning message
    error
        red error message
    """

    default = Style.RESET_ALL
    error = Style.BRIGHT + Fore.RED
    warning = Style.BRIGHT + Fore.YELLOW


#: Signature of :py:func:`warnings.showwarning`.
ShowWarning = Callable[[Warning | str, type[Warning], str, int, TextIO | None, str | None], None]

#: Signature of :py:func:`warnings.formatwarning`.
FormatWarning = Callable[[Warning | str, type[Warning], str, int, str | None], str]


class OutputHook:
    """
    Warning hook to reformat / restyle warning messages properly.
    """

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
        kwargs = {
            "message": message,
            "category": category.__name__,
            "filename": filename,
            "lineno": lineno,
            "line": line,
        }
        f = "%(filename)s:%(lineno)s:\n%(category)s: %(message)s\n" % kwargs
        return console(f, msg=Msg.warning, rtr=True)

    #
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
_progress_to_stderr: bool = False


@contextmanager
def quiet_mode(enabled: bool = True) -> Generator[bool, None, None]:
    """Temporarily silence progress messages and yield the previous setting."""
    global quiet
    previous, quiet = quiet, enabled
    try:
        yield previous
    finally:
        quiet = previous


def run(
    parser: argparse.ArgumentParser, args: argparse.Namespace, prepare: Callable[[], None]
) -> int:
    """Run a parsed command with predictable exit status and diagnostics."""
    global quiet, _progress_to_stderr
    previous_quiet = quiet
    previous_progress = _progress_to_stderr
    quiet = args.quiet
    _progress_to_stderr = getattr(args, "output_only", False)
    if quiet:
        warnings.simplefilter("ignore")

    try:
        if args.mem is not None:
            if args.mem <= 0 or sys.platform != "linux":
                parser.error("--mem expects a positive limit in MiB and is Linux-only")
            import resource

            limit = args.mem * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        if not hasattr(args, "func"):
            parser.print_help()
            return ExitCode.SUCCESS
        prepare()
        code = args.func(args)
        if code is None:
            return ExitCode.SUCCESS
        return ExitCode.FAILURE if code < 0 else code
    except KeyboardInterrupt:
        console("Interrupted.", msg=Msg.error, raw=True)
        return ExitCode.INTERRUPTED
    except Exception as exc:
        if args.debug:
            traceback.print_exc()
        else:
            detail = (
                str(exc)
                if isinstance(exc, (ConfigError, SetupError, ValueError, FileNotFoundError))
                else f"{type(exc).__name__}: {exc}"
            )
            console(f"Error: {detail}", msg=Msg.error, raw=True)
        return ExitCode.FAILURE
    finally:
        quiet = previous_quiet
        _progress_to_stderr = previous_progress


@overload
def console(
    message: object,
    msg: Msg = Msg.default,
    rtr: Literal[True] = True,
    raw: bool = False,
) -> str: ...


@overload
def console(
    message: object,
    msg: Msg = Msg.default,
    rtr: Literal[False] = False,
    raw: bool = False,
) -> None: ...


def console(
    message: object, msg: Msg = Msg.default, rtr: bool = False, raw: bool = False
) -> str | None:
    """
    Send a status message to stdout or a warning/error to stderr.

    Parameters
    ----------
    message : object
        Message to send
    msg : Msg
        Message type
    rtr : bool
        Return message instead of printing
    raw : bool
        Skip timestamp/colour formatting

    Returns
    -------
    None or str
        if rtr is specified returns formatted message, None otherwise
    """
    stream = sys.stdout if msg == Msg.default and not _progress_to_stderr else sys.stderr
    if raw:
        formatted = str(message)
    else:
        text = strftime("%X ") + str(message)
        formatted = f"{msg.value}{text}{Style.RESET_ALL}" if stream.isatty() else text
    if rtr:
        return formatted
    if not quiet or msg == Msg.error:
        print(formatted, file=stream)
    return None
