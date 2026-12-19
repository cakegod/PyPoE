"""Shared progress messages, warnings and scoped quiet mode."""

import os
import sys
from collections.abc import Generator
from contextlib import contextmanager
from enum import Enum

from colorama import Fore, Style


class Msg(Enum):
    default = Style.RESET_ALL
    error = Style.BRIGHT + Fore.RED
    warning = Style.BRIGHT + Fore.YELLOW


quiet: bool = False


@contextmanager
def quiet_mode(enabled: bool = True) -> Generator[bool, None, None]:
    """Temporarily silence progress messages and yield the previous setting.

    Yields:
        The computed value.
    """
    global quiet
    previous, quiet = quiet, enabled
    try:
        yield previous
    finally:
        quiet = previous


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


def single_line(message: str) -> str:
    """Snapshot notes, game labels and paths can contain terminal controls.

    Returns:
        The computed value.
    """
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in message)


def review(message: str) -> None:
    """A usable but incomplete draft must stay visibly distinct even under --quiet."""
    print(f"Review {single_line(message)}", file=sys.stderr, flush=True)


def summary_line(line: str) -> None:
    """Keep human-readable stdout summaries usable on legacy terminals."""
    try:
        print(line)
    except UnicodeEncodeError:
        print(line.replace(" · ", " | ").encode("ascii", "backslashreplace").decode())
