"""Materialize the English client tables for a particular release."""

import json
import struct
from dataclasses import asdict
from hashlib import sha256
from typing import TYPE_CHECKING
lazy from pathlib import Path

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile
from pypoe.game.formats.languages import LANGUAGE_SPEC, read_languages
from pypoe.game.formats.mat_table import MAT_SPEC, iter_mat_table
from pypoe.game.formats.table_paths import TableFile, poe2_tables, table_is_64bit
from pypoe.game.schemas.fields import TableSpec
from pypoe.game.storage.common import ParserError
from pypoe.support.progress import report_progress
from pypoe.wiki.poe2.catalog import Catalog, TableIssue
lazy from pypoe.export.context import DataContext

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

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


_INLINE: dict[str, tuple[str, TableSpec, Callable[[bytes], Iterable[Sequence[object]]]]] = {
    "data/balance/languages.dat": ("languages", LANGUAGE_SPEC, read_languages),
    "data/mat_table.dat": ("mat_table", MAT_SPEC, iter_mat_table),
}


def _add_table(
    context: DataContext, catalog: Catalog, entry: TableFile, name: str, row: dict[str, object]
) -> None:
    if not (bool(path := entry.path)):
        catalog.record(name, TableIssue.ABSENT)
        row["status"] = TableIssue.ABSENT
        return
    raw = context.file_system.get_file(path)
    row["sha256"] = sha256(raw).hexdigest()
    if entry.known:
        table = DatFile(entry.key, context.specification).read(
            raw, use_dat_value=False, x64=table_is_64bit(path), defer_cells=True
        )
        row["fields"] = list(table.specification.fields)
        dataset = catalog.add(name, table)
    elif bool(inline := _INLINE.get(path.casefold())):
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
    row.update(asdict(dataset))
    if name in catalog.unindexed:
        row["unindexed"] = catalog.unindexed[name]
    row["status"] = "ready"


def build_catalog(
    context: DataContext, output: Path
) -> tuple[Catalog, dict[str, dict[str, object]]]:
    if context.game != _POE2 or context.patch is None or context.language != "English":
        raise ValueError("A pinned English PoE 2 client is required for catalog data")
    report_progress("Finding game tables")
    index = context.file_system.index
    if index is None:
        raise ValueError("An indexed PoE 2 client is required for table discovery")
    spec = context.specification
    entries = list(poe2_tables(index, spec))
    catalog = Catalog(
        output / "data",
        context.patch.value,
        expected=frozenset(entry.key.removesuffix(".dat") for entry in entries),
        layout_digest=spec.layout_digest(),
    )
    records: dict[str, dict[str, object]] = {}
    for number, entry in enumerate(entries):
        name = entry.key.removesuffix(".dat")
        report_progress("Building game tables", number, len(entries), "tables", detail=name)
        row: dict[str, object] = {"path": entry.path}
        records[name] = row
        before = len(catalog.shards)
        try:
            _add_table(context, catalog, entry, name, row)
        except _CATALOG_FAILURES as exc:
            issue = TableIssue.UNKNOWN if isinstance(exc, _UnknownLayoutError) else TableIssue.ERROR
            while len(catalog.shards) > before:
                _, failed_path = catalog.shards.popitem()
                failed_path.unlink()
            catalog.record(name, issue)
            row.update(status=issue, reason=f"{type(exc).__name__}: {exc}")

    report_progress("Building game tables", len(entries), len(entries), "tables")
    tables = json.dumps(records, ensure_ascii=False, indent=2) + "\n"
    for filename, text in (("tables.json", tables), ("catalog.lua", catalog.manifest())):
        data = text.encode()
        if (output / filename).write_bytes(data) != len(data):
            raise OSError(f"Short write for {filename}")
    return catalog, records
