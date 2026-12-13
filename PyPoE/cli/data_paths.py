"""Command-line options for selecting a game installation or cached build."""

import argparse
from pathlib import Path

from PyPoE.cli.arguments import nonblank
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
    parser.add_argument(
        "--language",
        type=_parse_language,
        metavar="NAME",
        help="PoE 2 only: override the saved language. With --data-dir, skip the default profile.",
    )


def read_language(args: argparse.Namespace) -> Language:
    # The numbered guide uses the saved language and has no override option.
    if (language := getattr(args, "language", None)) is not None:
        return language
    from PyPoE.wiki.parser_base import get_language

    return get_language()


def add_data_arguments(parser: argparse.ArgumentParser, *, poe1_only: bool = False) -> None:
    sources = parser.add_mutually_exclusive_group() if poe1_only else parser
    sources.add_argument(
        "--data-dir", type=nonblank, metavar="DIR", help="Read a game folder or downloaded build"
    )
    sources.add_argument(
        "--patch",
        type=parse_patch,
        metavar="BUILD",
        help="Select a cached build"
        if poe1_only
        else "Select a cached build or specify the layout of local PoE 2 files",
    )


def gem_source(args: argparse.Namespace) -> tuple[Path, PatchVersion]:
    """Resolve the same local game as gem find, then pin its build for reporting."""
    from PyPoE.game.source.discovery import resolve_data_root
    from PyPoE.game.source.manifest import poe2_build

    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    patch = poe2_build(root, args.patch)
    if patch is None:
        raise ValueError(f"Unknown PoE 2 build in {root}. Specify --patch BUILD for these files.")
    return root, patch
