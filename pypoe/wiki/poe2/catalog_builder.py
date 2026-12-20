"""Materialize the English client tables for a particular release."""

import gc
import json
import struct
from hashlib import sha256
from typing import TYPE_CHECKING, final
lazy from pathlib import Path

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile
from pypoe.game.formats.languages import LANGUAGE_SPEC, read_languages
from pypoe.game.formats.mat_table import MAT_SPEC, read_mat_table
from pypoe.game.formats.table_paths import TableFile, poe2_tables, table_is_64bit
from pypoe.game.schemas.fields import TableSpec
from pypoe.game.storage.common import ParserError
from pypoe.support.progress import report_progress
from pypoe.wiki.poe2.catalog import Catalog, TableIssue
lazy from pypoe.export.context import DataContext

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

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


@final
class _CatalogBuilder:
    """Decode each table once and retain only the catalog rows and shards."""

    def __init__(self, context: DataContext, output: Path) -> None:
        self.context = context
        self.output = output
        self.records: dict[str, dict[str, object]] = {}
        self.file_system = context.file_system
        self.spec = context.specification
        self.entries: list[TableFile] = []
        self.catalog: Catalog | None = None

    def run(self) -> tuple[Catalog, dict[str, dict[str, object]]]:
        if (
            self.context.game != _POE2
            or self.context.patch is None
            or self.context.language != "English"
        ):
            raise ValueError("A pinned English PoE 2 client is required for catalog data")
        report_progress("Finding game tables")
        if self.file_system.index is None:
            raise ValueError("An indexed PoE 2 client is required for table discovery")
        self.entries = list(poe2_tables(self.file_system.index, self.spec))
        expected = frozenset(entry.key.removesuffix(".dat") for entry in self.entries)
        self.catalog = Catalog(
            self.output / "data",
            self.context.patch.value,
            expected=expected,
            layout_digest=self.spec.layout_digest(),
        )
        for number, entry in enumerate(self.entries, 1):
            self._process_entry(number, entry)
        self._write_outputs()
        return self.catalog, self.records

    def _fill_row(self, entry: TableFile, path: str, name: str, row: dict[str, object]) -> None:
        catalog = self._require_catalog()
        raw = self.file_system.get_file(path)
        row["sha256"] = sha256(raw).hexdigest()
        if entry.known:
            table = DatFile(entry.key, self.spec).read(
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

    def _process_entry(self, number: int, entry: TableFile) -> None:
        catalog = self._require_catalog()
        name = entry.key.removesuffix(".dat")
        report_progress(
            "Building game tables", number - 1, len(self.entries), "tables", detail=name
        )
        row: dict[str, object] = {"path": entry.path}
        self.records[name] = row
        if not entry.path:
            catalog.record(name, TableIssue.ABSENT)
            row["status"] = TableIssue.ABSENT
            return
        before = len(catalog.shards)
        try:
            self._fill_row(entry, entry.path, name, row)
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

    def _write_outputs(self) -> None:
        catalog = self._require_catalog()
        report_progress("Building game tables", len(self.entries), len(self.entries), "tables")
        tables_text = json.dumps(self.records, ensure_ascii=False, indent=2) + "\n"
        if (self.output / "tables.json").write_text(tables_text, encoding="utf-8") != len(
            tables_text
        ):
            raise OSError("Short write for tables.json")
        manifest_bytes = catalog.manifest().encode()
        if (self.output / "catalog.lua").write_bytes(manifest_bytes) != len(manifest_bytes):
            raise OSError("Short write for catalog.lua")

    def _require_catalog(self) -> Catalog:
        if self.catalog is None:
            raise RuntimeError("Catalog builder has not started")
        return self.catalog


def build_catalog(
    context: DataContext, output: Path
) -> tuple[Catalog, dict[str, dict[str, object]]]:
    return _CatalogBuilder(context, output).run()
