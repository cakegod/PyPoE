"""Shell-independent command-line conventions shared by lower layers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypedDict, Unpack

from pypoe.support.atomic import new_directory, require_new

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Iterable

__all__ = [
    "ArgumentCallOptions",
    "ArgumentOptions",
    "ParserTarget",
    "TerminalArgs",
    "new_directory",
    "page_filename",
    "register_argument",
    "require_new",
    "single_value",
    "suggested_file",
]

_MIN_QUOTED_LENGTH = 2


class TerminalArgs(Protocol):
    """Typed values produced by argparse for the terminal launcher."""

    config: Path | None
    data_dir: str | None
    game: int
    language: str | None
    offline: bool
    view: str | None


class ArgumentOptions(TypedDict, total=False):
    action: str | type[argparse.Action]
    nargs: int | str | None
    choices: Iterable[object]
    required: bool
    dest: str
    default: object
    const: object


class ArgumentCallOptions(ArgumentOptions, total=False):
    type: Callable[[str], object] | str
    help: str | None
    metavar: str | tuple[str, ...] | None
    version: str


class ParserTarget(Protocol):
    """Public surface shared by argparse parsers, argument groups and scopes."""

    def add_argument(
        self,
        *_names: str,
        action: str | type[argparse.Action] = ...,
        nargs: int | str | None = None,
        default: object = ...,
        type: Callable[[str], object] | str = ...,
        choices: Iterable[object] | None = ...,
        required: bool = ...,
        help: str | None = ...,
        metavar: str | tuple[str, ...] | None = ...,
        dest: str | None = ...,
        version: str = ...,
        **kwargs: object,
    ) -> argparse.Action: ...

    def add_argument_group(
        self,
        title: str | None = None,
        description: str | None = None,
    ) -> ParserTarget: ...

    def add_mutually_exclusive_group(self, *, required: bool = False) -> ParserTarget: ...
    def set_defaults(self, **kwargs: object) -> None: ...


def register_argument(
    parser: ParserTarget, *names: str, **options: Unpack[ArgumentCallOptions]
) -> None:
    """Add one argument and keep its action valid."""
    action = parser.add_argument(*names, **options)
    if not action.dest:
        action.dest = "value"


def page_filename(name: str | None, fallback: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or fallback).strip(" .") or fallback


def suggested_file(name: str, suffix: str, folder: Path | None = None) -> Path:
    if folder is None:
        folder = Path()
    """Offer the same unused, portable filename in the guide and the browser."""
    stem = page_filename(name, "draft").replace("\u00a0", " ").replace("\u202f", " ")
    # Leave room for a numbered suffix even on filesystems with byte limits.
    stem = stem.encode("utf-8")[:200].decode("utf-8", "ignore").rstrip(" .") or "draft"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])", stem.partition(".")[0]):
        stem = "_" + stem
    path = folder / f"{stem}{suffix}"
    number = 1
    while path.exists() or path.is_symlink():
        number += 1
        path = folder / f"{stem} ({number}){suffix}"
    return path


def single_value(value: str) -> str:
    """Accept surrounding shell quotes without interpreting shell syntax.

    Returns:
        The computed value.
    """
    value = value.strip()
    if len(value) >= _MIN_QUOTED_LENGTH and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value
