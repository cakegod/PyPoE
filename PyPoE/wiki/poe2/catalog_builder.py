"""Materialize the English client tables for a particular release."""

import gc
import json
from collections.abc import Callable, Sequence
from hashlib import sha256
from pathlib import Path

from PyPoE.export.context import DataContext
from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile
from PyPoE.game.formats.languages import LANGUAGE_SPEC, read_languages
from PyPoE.game.formats.mat_table import MAT_SPEC, read_mat_table
from PyPoE.game.formats.table_paths import poe2_tables, table_is_64bit
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.catalog import Catalog, TableIssue

_POE2 = 2

_INLINE: dict[str, tuple[str, TableSpec, Callable[[bytes], Sequence[Sequence[object]]]]] = {
    "data/balance/languages.dat": ("languages", LANGUAGE_SPEC, read_languages),
    "data/mat_table.dat": ("mat_table", MAT_SPEC, read_mat_table),
}


def build_catalog(
    context: DataContext, output: Path
) -> tuple[Catalog, dict[str, dict[str, object]]]:
    if context.game != _POE2 or context.patch is None or context.language != "English":
        msg = "A pinned English PoE 2 client is required for catalog data"
        raise ValueError(msg)
    report_progress("Finding game tables")
    fs, spec = context.file_system, context.specification
    if fs.index is None:
        msg = "An indexed PoE 2 client is required for table discovery"
        raise ValueError(msg)
    records: dict[str, dict[str, object]] = {}
    entries = list(poe2_tables(fs.index, spec))
    expected = frozenset(e.key.removesuffix(".dat") for e in entries)
    catalog = Catalog(
        output / "data", context.patch.value, expected=expected, layout_digest=spec.layout_digest()
    )
    for number, entry in enumerate(entries, 1):
        name = entry.key.removesuffix(".dat")
        report_progress("Building game tables", number - 1, len(entries), "tables", detail=name)
        row: dict[str, object] = {"path": entry.path}
        records[name] = row
        if not entry.path:
            catalog.record(name, TableIssue.ABSENT)
            row["status"] = TableIssue.ABSENT
            continue
        before = len(catalog.shards)
        issue = TableIssue.ERROR
        try:
            raw = fs.get_file(entry.path)
            row["sha256"] = sha256(raw).hexdigest()
            if entry.known:
                table = DatFile(entry.key, spec).read(
                    raw, use_dat_value=False, x64=table_is_64bit(entry.path)
                )
                row["fields"] = list(table.specification.fields)
                dataset = catalog.add(name, table)
                del table
            elif inline := _INLINE.get(entry.path.casefold()):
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
                issue = TableIssue.UNKNOWN
                msg = "Unknown client file layout. Cannot decode its fields."
                raise ValueError(msg)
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
        except Exception as exc:
            while len(catalog.shards) > before:
                _, path = catalog.shards.popitem()
                path.unlink()
            catalog.record(name, issue)
            row["status"] = issue
            row["reason"] = f"{type(exc).__name__}: {exc}"
        if number % 32 == 0 and gc.collect() < 0:
            msg = "Negative garbage collection count"
            raise RuntimeError(msg)

    report_progress("Building game tables", len(entries), len(entries), "tables")
    tables_text = json.dumps(records, ensure_ascii=False, indent=2) + "\n"
    if (output / "tables.json").write_text(tables_text, encoding="utf-8") != len(tables_text):
        msg = "Short write for tables.json"
        raise OSError(msg)
    manifest_bytes = catalog.manifest().encode()
    if (output / "catalog.lua").write_bytes(manifest_bytes) != len(manifest_bytes):
        msg = "Short write for catalog.lua"
        raise OSError(msg)
    return catalog, records
