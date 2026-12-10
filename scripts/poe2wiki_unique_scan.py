"""Scan every cached PoE 2 table for exact unique names.

This is a read-only evidence tool, not a wiki writer. It scans raw UTF-16
table bytes, then parses every table with a hit and prints the table, column
and row for each exact value.
"""

import argparse
import sys
from time import perf_counter

from PyPoE.poe import constants as gameconstants
from PyPoE.poe.file.dat import DatFile
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default="", help="PoE 2 Bundles2 cache directory")
    parser.add_argument(
        "--names",
        default="Widowhail,Ghostwrithe,The Everlasting Gaze",
        help="comma-separated exact names",
    )
    args = parser.parse_args()
    if not args.data_dir:
        parser.error("pass --data-dir")
    names = [name.strip() for name in args.names.split(",") if name.strip()]

    started = perf_counter()
    file_system = FileSystem(args.data_dir)
    specification = load(version=gameconstants.VERSION.POE2)
    paths = []
    for directory in file_system.index.directories.values():
        for name in directory.files:
            path = "%s/%s" % (directory.path or "", name)
            if path.lower().endswith((".dat", ".datc64")):
                paths.append(path)

    hits = 0
    scanned = 0
    tables = set()
    for path in paths:
        try:
            raw = file_system.get_file(path)
        except FileNotFoundError:
            continue
        scanned += 1
        encoded = [name.encode("utf-16-le") for name in names]
        encoded += [name.encode("utf-16-be") for name in names]
        if not any(value in raw for value in encoded):
            continue
        table_name = path.rsplit("/", 1)[-1]
        for suffix in (".datc64", ".dat64", ".dat"):
            if table_name.lower().endswith(suffix):
                table_name = table_name[: -len(suffix)] + ".dat"
                break
        canonical = next(
            (name for name in specification if name.lower() == table_name.lower()),
            None,
        )
        if canonical is None:
            continue
        data_file = DatFile(canonical, specification=specification)
        data_file.read(file_path_or_raw=raw, use_dat_value=False, x64=True)
        tables.add(canonical)
        for row_index, row in enumerate(data_file.reader):
            for column in data_file.reader.table_columns:
                value = row[column]
                if isinstance(value, str) and value in names:
                    hits += 1
                    print("%s\t%s\t%d\t%s" % (canonical, column, row_index, value))

    print("table paths indexed: %d" % len(paths))
    print("tables scanned: %d" % scanned)
    print("hit tables: %s" % ", ".join(sorted(tables)))
    print("exact name hits: %d" % hits)
    print("scan time: %.2f s" % (perf_counter() - started))
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
