"""Command-line options for selecting a game installation or cached build."""

import argparse
from pathlib import Path
from typing import Protocol, cast

from PyPoE.cli.arguments import add_text, register_argument
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.builds import PatchVersion


def parse_patch(value: str) -> PatchVersion:
    try:
        return PatchVersion(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _parse_language(value: str) -> Language:
    from PyPoE.support.settings import validate

    try:
        return Language(validate("language", value))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def add_read_language(parser: argparse.ArgumentParser) -> None:
    register_argument(
        parser,
        "--language",
        type=_parse_language,
        metavar="NAME",
        help="PoE 2 only: override the saved language. With --data-dir, skip the default profile.",
    )


class LanguageArgs(Protocol):
    language: Language | None


class SourceArgs(Protocol):
    data_dir: str | None
    patch: PatchVersion | None


def read_language(args: LanguageArgs) -> Language:
    # The numbered guide uses the saved language and has no override option.
    language = cast("Language | None", getattr(args, "language", None))
    if language is not None:
        return language
    from PyPoE.wiki.parser_base import get_language

    return get_language()


def add_data_arguments(parser: argparse.ArgumentParser, *, poe1_only: bool = False) -> None:
    sources = parser.add_mutually_exclusive_group() if poe1_only else parser
    add_text(sources, "--data-dir", "DIR", "Read a game folder or downloaded build")
    register_argument(
        sources,
        "--patch",
        type=parse_patch,
        metavar="BUILD",
        help="Select a cached build"
        if poe1_only
        else "Select a cached build or specify the layout of local PoE 2 files",
    )


def gem_source(args: SourceArgs) -> tuple[Path, PatchVersion]:
    """Resolve the same local game as gem find, then pin its build for reporting.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    from PyPoE.game.source.discovery import resolve_data_root
    from PyPoE.game.source.manifest import poe2_build

    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    patch = poe2_build(root, args.patch)
    if patch is None:
        msg = f"Unknown PoE 2 build in {root}. Specify --patch BUILD for these files."
        raise ValueError(msg)
    return root, patch
