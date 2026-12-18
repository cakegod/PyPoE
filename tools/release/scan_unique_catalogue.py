"""Scan every cached PoE 2 table for exact unique names.

This is a read-only evidence tool, not a wiki writer. It scans raw UTF-16
table bytes, then parses every table with a hit and prints the table, column
and row for each exact value.
"""

from __future__ import annotations

import argparse
import sys
from time import perf_counter
from typing import TYPE_CHECKING

from PyPoE.game import constants as gameconstants
from PyPoE.game.formats.dat import DatFile
from PyPoE.game.schemas import load
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.exit_codes import ExitCode

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from PyPoE.game.formats.dat import DatRecord, Table

_DEFAULT_NAMES = "Widowhail,Ghostwrithe,The Everlasting Gaze"


class _Options(argparse.Namespace):
    data_dir: str = ""
    names: str = _DEFAULT_NAMES


def _parse_options(argv: Sequence[str] | None) -> _Options:
    parser = argparse.ArgumentParser(description=__doc__)
    assert (
        parser.add_argument("--data-dir", default="", help="PoE 2 Bundles2 cache directory")
        is not None
    )
    assert (
        parser.add_argument(
            "--names",
            default=_DEFAULT_NAMES,
            help="comma-separated exact names",
        )
        is not None
    )
    options = _Options()
    assert parser.parse_args(argv, namespace=options) is not None
    if not options.data_dir:
        parser.error("pass --data-dir")
    return options


def _canonical_name(path: str, specification: Mapping[str, object]) -> str | None:
    table_name = path.rsplit("/", 1)[-1]
    for suffix in (".datc64", ".dat64", ".dat"):
        if table_name.lower().endswith(suffix):
            table_name = table_name[: -len(suffix)] + ".dat"
            break
    for name in specification:
        if name.lower() == table_name.lower():
            return name
    return None


def _scan_table(
    reader: Table, canonical: str, names: set[str], row_index: int, row: DatRecord
) -> int:
    hits = 0
    for column in reader.table_columns:
        value = row[column]
        if isinstance(value, str) and value in names:
            hits += 1
            print(f"{canonical}\t{column}\t{row_index}\t{value}")
    return hits


def main(argv: Sequence[str] | None = None) -> ExitCode:
    options = _parse_options(argv)
    names = {name.strip() for name in options.names.split(",") if name.strip()}
    started = perf_counter()
    file_system = FileSystem(options.data_dir)
    index = file_system.index
    if index is None:
        print(f"no bundle index found in {options.data_dir}", file=sys.stderr)
        return ExitCode.FAILURE
    specification = load(version=gameconstants.VERSION.POE2)
    paths: list[str] = []
    for directory in index.directories.values():
        for name in directory.files:
            path = f"{directory.path or ''}/{name}"
            if path.lower().endswith((".dat", ".datc64")):
                paths.append(path)

    hits = 0
    scanned = 0
    tables: set[str] = set()
    encoded_names = [name.encode("utf-16-le") for name in names]
    encoded_names += [name.encode("utf-16-be") for name in names]
    for path in paths:
        try:
            raw = file_system.get_file(path)
        except FileNotFoundError:
            continue
        scanned += 1
        if not any(value in raw for value in encoded_names):
            continue
        canonical = _canonical_name(path, specification)
        if canonical is None:
            continue
        data_file = DatFile(canonical, specification=specification)
        reader = data_file.read(file_path_or_raw=raw, use_dat_value=False, x64=True)
        tables.add(canonical)
        for row_index, row in enumerate(reader.table_data):
            hits += _scan_table(reader, canonical, names, row_index, row)

    print(f"table paths indexed: {len(paths)}")
    print(f"tables scanned: {scanned}")
    print(f"hit tables: {', '.join(sorted(tables))}")
    print(f"exact name hits: {hits}")
    print(f"scan time: {perf_counter() - started:.2f} s")
    return ExitCode.SUCCESS if hits else ExitCode.FAILURE


if __name__ == "__main__":
    sys.exit(main())
