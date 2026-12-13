"""Command-line options for selecting a game installation or cached build."""

import argparse

from PyPoE.game.source.builds import PatchVersion


def parse_patch(value: str) -> PatchVersion:
    try:
        return PatchVersion(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def add_data_arguments(parser: argparse.ArgumentParser, *, poe1_only: bool = False) -> None:
    sources = parser.add_mutually_exclusive_group() if poe1_only else parser
    sources.add_argument("--data-dir", metavar="DIR", help="Read a game folder or downloaded build")
    sources.add_argument(
        "--patch",
        type=parse_patch,
        metavar="BUILD",
        help="Select a cached build"
        if poe1_only
        else "Select a cached build or specify the layout of local PoE 2 files",
    )
