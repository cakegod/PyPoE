"""Generate ascendancy-class infoboxes from the PoE 2 cache, offline.

The live ascendancy pages contain the {{Ascendancy class}} infobox plus manual
prose, art, version history and passive tables. This tool builds only the
infobox. It never opens a wiki connection and never writes a wiki page.
"""

import argparse
import re
import sys
from pathlib import Path

from PyPoE.poe import constants as gameconstants
from PyPoE.poe.file.dat import RelationalReader
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load


def make_page(row):
    flavour = (row["FlavourText"] or "").replace("\r\n", "\n").replace("\r", "\n")
    return (
        "{{Ascendancy class\n"
        "|name = %s\n"
        "|flavour_text = ''%s''\n"
        "}}"
    ) % (row["Id"], flavour)


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, help="PoE 2 Bundles2 cache")
    parser.add_argument(
        "--name",
        action="append",
        default=[],
        help="only these live page names (repeatable); default: all",
    )
    parser.add_argument("--out-dir", default="", help="optional directory for .wiki files")
    parser.add_argument("--print", action="store_true", dest="show", help="print page text")
    args = parser.parse_args()

    file_system = FileSystem(args.data_dir)
    specification = load(version=gameconstants.VERSION.POE2)
    reader = RelationalReader(
        path_or_file_system=file_system,
        specification=specification,
        read_options={"use_dat_value": False, "auto_build_index": True, "x64": True},
        raise_error_on_missing_relation=False,
    )

    rows = []
    for row in reader["Ascendancy.dat"].table_data:
        name = row["Name"] or ""
        if not name or name.startswith(("[DNT", "[UNUSED")) or row["Disabled"]:
            continue
        if args.name and name not in args.name:
            continue
        if not row["Id"]:
            raise ValueError("ascendancy %s has no internal Id" % name)
        if not row["FlavourText"]:
            raise ValueError("ascendancy %s has no FlavourText" % name)
        rows.append(row)

    if not rows:
        parser.error("no ascendancy rows matched")

    out_dir = Path(args.out_dir) if args.out_dir else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    for row in rows:
        text = make_page(row)
        if args.show:
            print("===== %s =====" % row["Name"])
            print(text)
        if out_dir:
            (out_dir / (safe_name(row["Name"]) + ".wiki")).write_text(text, encoding="utf-8")

    print("generated: %d" % len(rows))
    print("fields: name=%d flavour_text=%d" % (len(rows), len(rows)))
    print("body fields: prose, official art, version history, passive table: unresolved")
    return 0


if __name__ == "__main__":
    sys.exit(main())
