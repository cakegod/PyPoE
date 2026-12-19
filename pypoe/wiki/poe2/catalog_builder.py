"""Materialize the English client tables for a particular release."""

import gc
import json
import struct
from collections.abc import Callable, Sequence
from hashlib import sha256
from pathlib import Path

from pypoe.export.context import DataContext
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile
from pypoe.game.formats.languages import LANGUAGE_SPEC, read_languages
from pypoe.game.formats.mat_table import MAT_SPEC, read_mat_table
from pypoe.game.formats.table_paths import TableFile, poe2_tables, table_is_64bit
from pypoe.game.schemas.fields import TableSpec
from pypoe.game.storage.common import ParserError
from pypoe.support.progress import report_progress
from pypoe.wiki.poe2.catalog import Catalog, TableIssue

_POE2 = 2
_CATALOG_FAILURES = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    RuntimeError,
    ParserError,
    struct.error,
)


class _UnknownLayoutError(ValueError):
    """A client file has no recognized table layout."""


_INLINE: dict[str, tuple[str, TableSpec, Callable[[bytes], Sequence[Sequence[object]]]]] = {
    "data/balance/languages.dat": ("languages", LANGUAGE_SPEC, read_languages),
    "data/mat_table.dat": ("mat_table", MAT_SPEC, read_mat_table),
}


def build_catalog(
    context: DataContext, output: Path
) -> tuple[Catalog, dict[str, dict[str, object]]]:
    if context.game != _POE2 or context.patch is None or context.language != "English":
        raise ValueError("A pinned English PoE 2 client is required for catalog data")
    report_progress("Finding game tables")
    fs, spec = context.file_system, context.specification
    if fs.index is None:
        raise ValueError("An indexed PoE 2 client is required for table discovery")
    records: dict[str, dict[str, object]] = {}
    entries = list(poe2_tables(fs.index, spec))
    expected = frozenset(e.key.removesuffix(".dat") for e in entries)
    catalog = Catalog(
        output / "data", context.patch.value, expected=expected, layout_digest=spec.layout_digest()
    )

    def fill_row(entry: TableFile, path: str, name: str, row: dict[str, object]) -> None:
        raw = fs.get_file(path)
        row["sha256"] = sha256(raw).hexdigest()
        if entry.known:
            table = DatFile(entry.key, spec).read(
                raw, use_dat_value=False, x64=table_is_64bit(path)
            )
            row["fields"] = list(table.specification.fields)
            dataset = catalog.add(name, table)
            del table
        elif inline := _INLINE.get(path.casefold()):
            layout, schema, decode = inline
            row.update(layout=layout, fields=list(schema.fields))
            dataset = catalog.add_rows(name, schema, decode(raw))
        elif raw == bytes(4) + DAT_FILE_MAGIC_NUMBER:
            # This proves zero rows, not a layout for a future nonempty build.
            row.update(layout="empty", fields=[])
            dataset = catalog.add_rows(name, TableSpec(), [])
        else:
            # A .dat extension alone does not establish a DAT row count.
            row["size"] = len(raw)
            raise _UnknownLayoutError
        row.update(
            name=dataset.name,
            digest=dataset.digest,
            count=dataset.count,
            key=dataset.key,
            build=dataset.build,
        )
        if name in catalog.unindexed:
            row["unindexed"] = catalog.unindexed[name]
        row["status"] = "ready"

    for number, entry in enumerate(entries, 1):
        name = entry.key.removesuffix(".dat")
        report_progress("Building game tables", number - 1, len(entries), "tables", detail=name)
        path = entry.path
        row: dict[str, object] = {"path": path}
        records[name] = row
        if not path:
            catalog.record(name, TableIssue.ABSENT)
            row["status"] = TableIssue.ABSENT
            continue
        before = len(catalog.shards)
        try:
            fill_row(entry, path, name, row)
        except _CATALOG_FAILURES as exc:
            issue = TableIssue.UNKNOWN if isinstance(exc, _UnknownLayoutError) else TableIssue.ERROR
            while len(catalog.shards) > before:
                _, failed_path = catalog.shards.popitem()
                failed_path.unlink()
            catalog.record(name, issue)
            row["status"] = issue
            row["reason"] = f"{type(exc).__name__}: {exc}"
        if number % 32 == 0 and gc.collect() < 0:
            raise RuntimeError("Negative garbage collection count")

    report_progress("Building game tables", len(entries), len(entries), "tables")
    tables_text = json.dumps(records, ensure_ascii=False, indent=2) + "\n"
    if (output / "tables.json").write_text(tables_text, encoding="utf-8") != len(tables_text):
        raise OSError("Short write for tables.json")
    manifest_bytes = catalog.manifest().encode()
    if (output / "catalog.lua").write_bytes(manifest_bytes) != len(manifest_bytes):
        raise OSError("Short write for catalog.lua")
    return catalog, records
