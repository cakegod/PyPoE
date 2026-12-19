"""Shared progress messages, warnings and scoped quiet mode."""

import os
import sys
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from enum import Enum
from typing import Protocol, TypeAlias

from colorama import Fore, Style


class Msg(Enum):
    default = Style.RESET_ALL
    error = Style.BRIGHT + Fore.RED
    warning = Style.BRIGHT + Fore.YELLOW


_quiet: ContextVar[bool] = ContextVar("quiet", default=False)
ModeFlag: TypeAlias = bool
_QUIET_DEFAULT = True


@contextmanager
def quiet_mode(enabled: ModeFlag = _QUIET_DEFAULT) -> Generator[bool, None, None]:
    """Temporarily silence progress messages and yield the previous setting.

    Yields:
        The computed value.
    """
    previous = _quiet.get()
    token = _quiet.set(enabled)
    try:
        yield previous
    finally:
        _quiet.reset(token)


def console(message: object, msg: Msg = Msg.default) -> None:
    """Write progress and diagnostics to stderr. Errors always reach the editor."""
    if _quiet.get() and msg != Msg.error:
        return
    if msg != Msg.default:
        label = "Warning:" if msg == Msg.warning else "Error:"
        if sys.stderr.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb":
            label = f"{msg.value}{label}{Style.RESET_ALL}"
        message = f"{label} {message}"
    _write(sys.stderr, str(message))


def single_line(message: str) -> str:
    """Snapshot notes, game labels and paths can contain terminal controls.

    Returns:
        The computed value.
    """
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in message)


def review(message: str) -> None:
    """A usable but incomplete draft must stay visibly distinct even under --quiet."""
    _write(sys.stderr, f"Review {single_line(message)}")


def summary_line(line: str) -> None:
    """Keep human-readable stdout summaries usable on legacy terminals."""
    try:
        _write(sys.stdout, line)
    except UnicodeEncodeError:
        _write(sys.stdout, line.replace(" · ", " | ").encode("ascii", "backslashreplace").decode())


class _TextStream(Protocol):
    def write(self, text: str, /) -> int | None:
        del self, text
        raise NotImplementedError

    def flush(self) -> object:
        del self
        raise NotImplementedError


def _write(stream: _TextStream, line: str) -> None:
    written = stream.write(f"{line}\n")
    if written is not None and written != len(line) + 1:
        raise OSError("Short write")
    if stream.flush() is not None:
        raise OSError("Unexpected flush result")


def __getattr__(name: str) -> bool:
    if name == "quiet":
        return _quiet.get()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
