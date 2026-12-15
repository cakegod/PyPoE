"""Materialize the English client tables for a particular release."""

import gc
import json
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from PyPoE.game.formats.dat import DatFile
from PyPoE.game.formats.table_paths import poe2_tables, table_is_64bit
from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.catalog import Catalog
from PyPoE.wiki.poe2.parser import DataContext


def build_catalog(context: DataContext, output: Path) -> tuple[Catalog, dict[str, dict]]:
    build = getattr(context.patch, "value", str(context.patch))
    report_progress("Finding game tables")
    fs, spec = context.file_system, context.specification
    if fs.index is None:
        raise ValueError("An indexed PoE 2 client is required for table discovery")
    catalog = Catalog(output / "data", build)
    records: dict[str, dict] = {}
    entries = list(poe2_tables(fs.index, spec))
    for number, entry in enumerate(entries, 1):
        name = entry.key.removesuffix(".dat")
        report_progress("Building game tables", number - 1, len(entries), "tables", detail=name)
        row: dict = {"path": entry.path}
        records[name] = row
        if not entry.path:
            row["status"] = "absent"
            continue
        before = len(catalog.shards)
        try:
            raw = fs.get_file(entry.path)
            row["sha256"] = sha256(raw).hexdigest()
            row["count"] = int.from_bytes(raw[:4], "little")
            if not entry.known:
                raise ValueError("New client table. Add a schema to decode its fields.")
            table = DatFile(entry.key, spec).read(
                raw, use_dat_value=False, x64=table_is_64bit(entry.path)
            )
            row["fields"] = list(table.specification.fields)
            row.update(asdict(catalog.add(name, table)))
            if name in catalog.unindexed:
                row["unindexed"] = catalog.unindexed[name]
            row["status"] = "ready"
            del table
        except Exception as exc:
            while len(catalog.shards) > before:
                _, path = catalog.shards.popitem()
                path.unlink()
            catalog.failures.add(name)
            if not entry.known:
                catalog.unsupported.add(name)
            row["status"] = "error" if entry.known else "unknown"
            row["reason"] = f"{type(exc).__name__}: {exc}"
        if number % 32 == 0:
            gc.collect()

    report_progress("Building game tables", len(entries), len(entries), "tables")
    (output / "tables.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output / "catalog.lua").write_bytes(catalog.manifest().encode())
    return catalog, records
