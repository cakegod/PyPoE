"""Report whether PoE 2 unique pages can be built from the current tables.

This is a read-only probe, not a wiki writer. It exits 1 while the unique
base/mod/flavour link is absent and 0 if a UniqueItems table becomes usable.
"""

import argparse
import sys
from time import perf_counter

from PyPoE.poe import constants as gameconstants
from PyPoE.poe.file.dat import RelationalReader
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        default="",
        help="PoE 2 Bundles2 cache directory (default: PYPOE2_DATA_DIR)",
    )
    args = parser.parse_args()
    if not args.data_dir:
        parser.error("pass --data-dir or set PYPOE2_DATA_DIR")

    started = perf_counter()
    file_system = FileSystem(args.data_dir)
    specification = load(version=gameconstants.VERSION.POE2)
    reader = RelationalReader(
        path_or_file_system=file_system,
        specification=specification,
        read_options={"use_dat_value": False, "auto_build_index": True, "x64": True},
        raise_error_on_missing_relation=False,
    )

    layout = reader["UniqueStashLayout.dat"]
    names = [row["WordsKey"]["Text"] for row in layout if row["WordsKey"]]

    table_in_spec = "UniqueItems.dat" in specification
    table_in_index = False
    for path in ("Data/Balance/UniqueItems.datc64", "Data/UniqueItems.datc64"):
        try:
            file_system.get_file(path)
        except (FileNotFoundError, KeyError):
            continue
        table_in_index = True
        break

    elapsed = perf_counter() - started
    print("unique names in UniqueStashLayout.dat: %d" % len(names))
    print("UniqueItems.dat in specification: %s" % table_in_spec)
    print("UniqueItems.dat in bundle index: %s" % table_in_index)
    print("base item, drop level, implicit mods, explicit mods, flavour text: unresolved")
    print("probe time: %.2f s" % elapsed)
    if not table_in_spec and not table_in_index:
        print("status: blocked on the missing UniqueItems.dat mapping")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
