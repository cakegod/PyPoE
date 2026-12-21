"""Materialize the English client tables for a particular release."""

import json
import struct
from dataclasses import asdict, dataclass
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
from pypoe.wiki.poe2.catalog import Catalog, Dataset, TableIssue
lazy from pypoe.export.context import DataContext

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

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


def _language_cells(raw: bytes) -> Iterator[tuple[object, ...]]:
    return (record.cells() for record in read_languages(raw))


def _mat_cells(raw: bytes) -> Iterator[tuple[object, ...]]:
    return (record.cells() for record in iter_mat_table(raw))


_INLINE: dict[str, tuple[str, TableSpec, Callable[[bytes], Iterable[Sequence[object]]]]] = {
    "data/balance/languages.dat": ("languages", LANGUAGE_SPEC, _language_cells),
    "data/mat_table.dat": ("mat_table", MAT_SPEC, _mat_cells),
}


@dataclass(frozen=True, slots=True)
class ReadyTable:
    path: str
    sha256: str
    fields: tuple[str, ...]
    dataset: Dataset
    layout: str | None = None
    unindexed: Mapping[str, list[int]] | None = None


@dataclass(frozen=True, slots=True)
class AbsentTable:
    issue: TableIssue = TableIssue.ABSENT


@dataclass(frozen=True, slots=True)
class FailedTable:
    path: str
    issue: TableIssue
    reason: str
    sha256: str | None = None
    size: int | None = None


type TableRecord = ReadyTable | AbsentTable | FailedTable


def _decode_table(
    context: DataContext, catalog: Catalog, entry: TableFile, raw: bytes, path: str
) -> tuple[tuple[str, ...], Dataset, str | None]:
    name = entry.key.removesuffix(".dat")
    if entry.known:
        table = DatFile(entry.key, context.specification).read(
            raw, use_dat_value=False, x64=table_is_64bit(path), defer_cells=True
        )
        return tuple(table.specification.fields), catalog.add(name, table), None
    if inline := _INLINE.get(path.casefold()):
        layout, schema, decode = inline
        return tuple(schema.fields), catalog.add_rows(name, schema, decode(raw)), layout
    if raw == bytes(4) + DAT_FILE_MAGIC_NUMBER:
        # This proves zero rows, not a layout for a future nonempty build.
        return (), catalog.add_rows(name, TableSpec(), []), "empty"
    # A .dat extension alone does not establish a DAT row count.
    raise _UnknownLayoutError


def _add_table(context: DataContext, catalog: Catalog, entry: TableFile, name: str) -> TableRecord:
    if not (path := entry.path):
        catalog.record(name, TableIssue.ABSENT)
        return AbsentTable()
    raw: bytes | None = None
    digest: str | None = None
    before = len(catalog.shards)
    try:
        raw = context.file_system.get_file(path)
        digest = sha256(raw).hexdigest()
        fields, dataset, layout = _decode_table(context, catalog, entry, raw, path)
    except _CATALOG_FAILURES as exc:
        while len(catalog.shards) > before:
            _, failed_path = catalog.shards.popitem()
            failed_path.unlink()
        unknown = isinstance(exc, _UnknownLayoutError)
        issue = TableIssue.UNKNOWN if unknown else TableIssue.ERROR
        catalog.record(name, issue)
        size = len(raw) if unknown and raw is not None else None
        return FailedTable(path, issue, f"{type(exc).__name__}: {exc}", digest, size)
    return ReadyTable(path, digest, fields, dataset, layout, catalog.unindexed.get(name))


def _json_record(row: TableRecord) -> dict[str, object]:
    if isinstance(row, AbsentTable):
        return {"path": None, "status": row.issue}
    if isinstance(row, FailedTable):
        result: dict[str, object] = {
            "path": row.path,
            "status": row.issue,
            "reason": row.reason,
        }
        if row.sha256 is not None:
            result["sha256"] = row.sha256
        if row.size is not None:
            result["size"] = row.size
        return result
    result = {"path": row.path, "sha256": row.sha256, "fields": list(row.fields)}
    if row.layout is not None:
        result["layout"] = row.layout
    result.update(asdict(row.dataset))
    if row.unindexed is not None:
        result["unindexed"] = row.unindexed
    result["status"] = "ready"
    return result


def build_catalog(context: DataContext, output: Path) -> tuple[Catalog, dict[str, TableRecord]]:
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
    records: dict[str, TableRecord] = {}
    for number, entry in enumerate(entries):
        name = entry.key.removesuffix(".dat")
        report_progress("Building game tables", number, len(entries), "tables", detail=name)
        records[name] = _add_table(context, catalog, entry, name)

    report_progress("Building game tables", len(entries), len(entries), "tables")
    tables = (
        json.dumps(
            {name: _json_record(row) for name, row in records.items()}, ensure_ascii=False, indent=2
        )
        + "\n"
    )
    for filename, text in (("tables.json", tables), ("catalog.lua", catalog.manifest())):
        data = text.encode()
        if (output / filename).write_bytes(data) != len(data):
            raise OSError(f"Short write for {filename}")
    return catalog, records
