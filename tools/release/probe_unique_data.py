"""Cross-check an offline PoE 2 snapshot against the client's unique stash names.

With --snapshot, report coverage only. Without it, probe whether a direct
unique-to-item table is available, exiting 1 when that mapping is absent.
Neither mode downloads data or writes to the wiki.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING, cast

from PyPoE.game.formats.dat import DatFile
from PyPoE.game.formats.table_paths import find_table, table_is_64bit
from PyPoE.game.schemas import load_for_poe2_patch
from PyPoE.game.source.manifest import poe2_build
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.wiki.poe2.uniques import UniquesParser

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PyPoE.export.options import BuilderOptions
    from PyPoE.game.formats.dat import DatRecord


class _Options(argparse.Namespace):
    data_dir: Path = Path()
    unique_file: Path | None = None
    check_bases: bool = False


def _text(row: DatRecord, key: str) -> str:
    value = row[key]
    if not isinstance(value, str):
        msg = f"Expected text in column {key}"
        raise TypeError(msg)
    return value


def _optional_text(row: DatRecord, key: str) -> str:
    value = row[key]
    if value is None:
        return ""
    if not isinstance(value, str):
        msg = f"Expected text in column {key}"
        raise TypeError(msg)
    return value


def _stash_names(
    layout: Sequence[DatRecord], words: Sequence[DatRecord]
) -> tuple[Counter[str], set[tuple[str, str]]]:
    """Read unique stash names and former-to-current display names.

    Returns:
        Display-name counts and rename pairs.

    Raises:
        ValueError: A relation key or display name is invalid.
    """
    names: Counter[str] = Counter()
    renames: set[tuple[str, str]] = set()
    for slot in layout:
        key = slot["WordsKey"]
        if key is None:
            continue
        if not isinstance(key, int) or not 0 <= key < len(words):
            msg = f"Invalid WordsKey {key!r} in UniqueStashLayout"
            raise ValueError(msg)
        word = words[key]
        old = _optional_text(word, "Text")
        name = _optional_text(word, "Text2") or old
        if not name:
            msg = f"Missing name at Words row {key}"
            raise ValueError(msg)
        names[name] += 1
        if old and old != name:
            renames.add((old, name))
    if not names:
        msg = "No named slots in UniqueStashLayout"
        raise ValueError(msg)
    return names, renames


def _compare(snapshot: UniquesParser, names: Counter[str], renames: set[tuple[str, str]]) -> None:
    current = snapshot.names
    missing = names.keys() - current
    extra = current - names.keys()
    print(f"Exact matches: {len(current & names.keys())}")
    print(f"Stash only ({len(missing)}): " + ", ".join(sorted(missing)))
    print(f"Snapshot only ({len(extra)}): " + ", ".join(sorted(extra)))
    print("Multiple slots: " + ", ".join(f"{n} ({c})" for n, c in sorted(names.items()) if c > 1))
    for old, new in sorted(renames):
        if snapshot.aliases.get(old) != new:
            print(f"Review name: {old} -> {new}")
    print("Stash names do not establish acquisition, base type or modifiers.")


def _check_bases(
    snapshot: UniquesParser, bases: Sequence[DatRecord], classes: Sequence[DatRecord]
) -> bool:
    """Check that the base/class pair exists, not that it belongs to a particular unique.

    Returns:
        True when every snapshot unique has a known base/class pair.

    Raises:
        ValueError: A base item references an invalid ItemClass.
    """
    pairs: set[tuple[str, str]] = set()
    for base in bases:
        key = base["ItemClass"]
        if not isinstance(key, int) or not 0 <= key < len(classes):
            msg = f"Invalid ItemClass {key!r} in BaseItemTypes"
            raise ValueError(msg)
        pairs.add((_text(base, "Name"), _text(classes[key], "Id")))
    unmatched = [row for row in snapshot.uniques if (row.base_item, row.class_id) not in pairs]
    total = len(snapshot.uniques)
    print(f"Known client base/class pairs: {total - len(unmatched)}/{total} drafts")
    for row in unmatched:
        print(f"Review base: {row.name} -> {row.base_item} ({row.class_id})")
    return not unmatched


def _parse_options(argv: Sequence[str] | None) -> tuple[argparse.ArgumentParser, _Options]:
    parser = argparse.ArgumentParser(description=__doc__)
    assert (
        parser.add_argument(
            "--data-dir", type=Path, required=True, help="Local PoE 2 build directory"
        )
        is not None
    )
    assert (
        parser.add_argument(
            "--snapshot", dest="unique_file", type=Path, help="Compare a candidate snapshot"
        )
        is not None
    )
    assert (
        parser.add_argument(
            "--check-bases",
            action="store_true",
            help="Also validate base/class pairs against local BaseItemTypes and ItemClasses.",
        )
        is not None
    )
    options = parser.parse_args(argv, namespace=_Options())
    if options.check_bases and options.unique_file is None:
        parser.error("--check-bases requires --snapshot")
    return parser, options


def main(argv: Sequence[str] | None = None) -> int:
    _, args = _parse_options(argv)
    started = perf_counter()
    patch = poe2_build(args.data_dir)
    specification = load_for_poe2_patch(patch)
    file_system = FileSystem(str(args.data_dir), sparse_lookup=True)

    def read(name: str) -> list[DatRecord]:
        # Resolve only the WordsKey join. Following every relation in Words would
        # require unrelated bundles such as Tags in an otherwise two-table cache.
        path, data = find_table(name, file_system.get_file, sequel=2)
        table = DatFile(name, specification).read(
            data, use_dat_value=False, x64=table_is_64bit(path)
        )
        return table.table_data

    names, renames = _stash_names(read("UniqueStashLayout.dat"), read("Words.dat"))
    print(f"Build: {patch.value if patch else 'unversioned'}")
    print(f"UniqueStashLayout: {names.total()} named slots, {len(names)} distinct display names")
    if args.unique_file:
        snapshot = UniquesParser(None, cast("BuilderOptions", cast("object", args)))
        _compare(snapshot, names, renames)
        if args.check_bases and not _check_bases(
            snapshot, read("BaseItemTypes.dat"), read("ItemClasses.dat")
        ):
            return 1
        return 0

    table_in_spec = "UniqueItems.dat" in specification
    try:
        index = file_system.index
        _path, _data = find_table(
            "UniqueItems", index.get_file_record if index else file_system.get_file, sequel=2
        )
        table_in_index = True
    except FileNotFoundError:
        table_in_index = False

    print(f"UniqueItems.dat in specification: {table_in_spec}")
    print(f"UniqueItems.dat in bundle index: {table_in_index}")
    print("base item, drop level, implicit mods, explicit mods, flavour text: unresolved")
    print(f"probe time: {perf_counter() - started:.2f} s")
    if not table_in_spec and not table_in_index:
        print("status: blocked on the missing UniqueItems.dat mapping")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(str(error))
