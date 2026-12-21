"""Materialize the English client tables for a particular release."""

import json
import struct
from dataclasses import asdict, dataclass
from enum import StrEnum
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


class TableLayout(StrEnum):
    LANGUAGES = "languages"
    MAT_TABLE = "mat_table"
    EMPTY = "empty"


@dataclass(frozen=True, slots=True)
class _InlineLayout:
    layout: TableLayout
    schema: TableSpec
    decode: Callable[[bytes], Iterable[Sequence[object]]]


def _language_cells(raw: bytes) -> Iterator[tuple[object, ...]]:
    return (record.cells() for record in read_languages(raw))


def _mat_cells(raw: bytes) -> Iterator[tuple[object, ...]]:
    return (record.cells() for record in iter_mat_table(raw))


_INLINE: dict[str, _InlineLayout] = {
    "data/balance/languages.dat": _InlineLayout(
        TableLayout.LANGUAGES, LANGUAGE_SPEC, _language_cells
    ),
    "data/mat_table.dat": _InlineLayout(TableLayout.MAT_TABLE, MAT_SPEC, _mat_cells),
}


@dataclass(frozen=True, slots=True)
class ReadyTable:
    path: str
    sha256: str
    fields: tuple[str, ...]
    dataset: Dataset
    layout: TableLayout | None = None
    unindexed: Mapping[str, list[int]] | None = None


@dataclass(frozen=True, slots=True)
class AbsentTable:
    issue: TableIssue = TableIssue.ABSENT


@dataclass(frozen=True, slots=True)
class FailedTable:
    path: str
    reason: str


@dataclass(frozen=True, slots=True)
class HashedFailedTable(FailedTable):
    sha256: str


@dataclass(frozen=True, slots=True)
class UnknownLayoutTable(HashedFailedTable):
    size: int


type TableRecord = ReadyTable | AbsentTable | FailedTable


@dataclass(frozen=True, slots=True)
class _DecodedTable:
    fields: tuple[str, ...]
    dataset: Dataset
    layout: TableLayout | None


def _decode_table(
    context: DataContext, catalog: Catalog, entry: TableFile, raw: bytes, path: str
) -> _DecodedTable:
    name = entry.key.removesuffix(".dat")
    if entry.known:
        table = DatFile(entry.key, context.specification).read(
            raw, use_dat_value=False, x64=table_is_64bit(path), defer_cells=True
        )
        return _DecodedTable(tuple(table.specification.fields), catalog.add(name, table), None)
    if inline := _INLINE.get(path.casefold()):
        dataset = catalog.add_rows(name, inline.schema, inline.decode(raw))
        return _DecodedTable(tuple(inline.schema.fields), dataset, inline.layout)
    if raw == bytes(4) + DAT_FILE_MAGIC_NUMBER:
        # This proves zero rows, not a layout for a future nonempty build.
        return _DecodedTable((), catalog.add_rows(name, TableSpec(), []), TableLayout.EMPTY)
    # A .dat extension alone does not establish a DAT row count.
    raise _UnknownLayoutError


def _add_table(context: DataContext, catalog: Catalog, entry: TableFile, name: str) -> TableRecord:
    if not (path := entry.path):
        catalog.record(name, TableIssue.ABSENT)
        return AbsentTable()
    try:
        raw = context.file_system.get_file(path)
    except _CATALOG_FAILURES as exc:
        catalog.record(name, TableIssue.ERROR)
        return FailedTable(path, f"{type(exc).__name__}: {exc}")
    digest = sha256(raw).hexdigest()
    before = len(catalog.shards)
    try:
        decoded = _decode_table(context, catalog, entry, raw, path)
    except _CATALOG_FAILURES as exc:
        while len(catalog.shards) > before:
            _, failed_path = catalog.shards.popitem()
            failed_path.unlink()
        reason = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, _UnknownLayoutError):
            catalog.record(name, TableIssue.UNKNOWN)
            return UnknownLayoutTable(path, reason, digest, len(raw))
        catalog.record(name, TableIssue.ERROR)
        return HashedFailedTable(path, reason, digest)
    return ReadyTable(
        path, digest, decoded.fields, decoded.dataset, decoded.layout, catalog.unindexed.get(name)
    )


def _json_record(row: TableRecord) -> dict[str, object]:
    if isinstance(row, AbsentTable):
        return {"path": None, "status": row.issue}
    if isinstance(row, UnknownLayoutTable):
        return {
            "path": row.path,
            "status": TableIssue.UNKNOWN,
            "reason": row.reason,
            "sha256": row.sha256,
            "size": row.size,
        }
    if isinstance(row, HashedFailedTable):
        return {
            "path": row.path,
            "status": TableIssue.ERROR,
            "reason": row.reason,
            "sha256": row.sha256,
        }
    if isinstance(row, FailedTable):
        return {"path": row.path, "status": TableIssue.ERROR, "reason": row.reason}
    result: dict[str, object] = {
        "path": row.path,
        "sha256": row.sha256,
        "fields": list(row.fields),
    }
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
