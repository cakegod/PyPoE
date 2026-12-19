"""Portable command-line formatting helpers."""

from __future__ import annotations

import os
import shlex
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence


def _list2cmdline(seq: Iterable[str]) -> str:
    """Format arguments with the MS C runtime quoting rules.

    Returns:
        The formatted Windows command line.
    """
    result: list[str] = []
    for arg in (os.fsdecode(item) for item in seq):
        backslashes: list[str] = []
        if result:
            result.append(" ")
        needquote = " " in arg or "\t" in arg or not arg
        if needquote:
            result.append('"')
        for char in arg:
            if char == "\\":
                backslashes.append(char)
            elif char == '"':
                result.append("\\" * len(backslashes) * 2)
                backslashes = []
                result.append('\\"')
            else:
                if backslashes:
                    result.extend(backslashes)
                    backslashes = []
                result.append(char)
        if backslashes:
            result.extend(backslashes)
        if needquote:
            result.extend(backslashes)
            result.append('"')
    return "".join(result)


def format_command_line(words: Sequence[str]) -> str:
    """Format words for display in the current platform shell.

    Returns:
        A quoted command line on Windows or a POSIX shell line elsewhere.
    """
    return _list2cmdline(words) if os.name == "nt" else shlex.join(words)
