"""Stream indented or compact JSON in batches of rows."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from json import JSONEncoder
from math import isfinite
from typing import TYPE_CHECKING, cast

from pypoe.table_export.plan import DatExportError, ExportPlan, LoadedTable, row_batches

if TYPE_CHECKING:
    from pypoe.game.formats.dat import Table
    from pypoe.game.schemas.fields import Field, VirtualField

BATCH_ROWS = 512
Write = Callable[[str], int | None]


def _write(write: Write, text: str) -> None:
    written = write(text)
    if written is not None and written != len(text):
        raise OSError("Short write")


@dataclass(frozen=True, slots=True)
class JsonOptions:
    compact: bool = False
    ascii: bool = False
    objects: bool = False
    virtual_fields: bool = False
    record_length: bool = False


def _header(fields: Mapping[str, Field | VirtualField], *, by_name: bool) -> object:
    columns: dict[str, dict[str, object]] = {
        name: {"name": name, "rowid": index, **field.as_dict()}
        for index, (name, field) in enumerate(fields.items())
    }
    return columns if by_name else list(columns.values())


def can_stream_directly(plan: ExportPlan) -> bool:
    """Only a single fixed-width table without floats is safe before the last row.

    Returns:
        The computed value.
    """
    if len(plan.tables) != 1:
        return False
    fields = plan.specification[plan.tables[0].key].fields
    return all("|" not in f.type and f.type not in {"float", "double"} for f in fields.values())


def _finite(value: object) -> bool:
    if isinstance(value, list):
        return all(map(_finite, cast("list[object]", value)))
    return not isinstance(value, float) or isfinite(value)


def _check_numbers(reader: Table, batch: Sequence[Sequence[object]], start: int) -> None:
    # Only scan the batch that failed strict encoding, not every valid cell.
    for rowid, row in enumerate(batch, start):
        for name, value in zip(reader.specification.columns_data, row, strict=True):
            if not _finite(value):
                msg = (
                    f"{reader.file_name}: row {rowid}, column {name} contains a non-finite "
                    "number. JSON cannot represent NaN or infinity. Use --format parquet -o DIR "
                    "to preserve these values."
                )
                raise DatExportError(msg)


def _write_rows(write: Write, encoder: JSONEncoder, reader: Table, *, by_name: bool) -> None:
    names = reader.specification.columns_data
    wrote = False
    _write(write, "[")
    for start, batch in row_batches(reader, BATCH_ROWS):
        data = [dict(zip(names, row, strict=True)) for row in batch] if by_name else batch
        if wrote:
            _write(write, ",")
        wrote = True
        # Strip the outer brackets so batches form a single array.
        try:
            body = encoder.encode(data)[1:-1]
        except ValueError:
            _check_numbers(reader, batch, start)
            raise
        if bool(encoder.indent):
            body = body.removesuffix("\n").replace("\n", "\n        ")
        _write(write, body)
    _write(write, "\n        ]" if bool(wrote and encoder.indent) else "]")


def preview_table(table: LoadedTable, *, limit: int) -> str:
    """Return one bounded, compact table, marking a prefix with its full row count.

    Returns:
        The computed value.

    Raises:
        DatExportError: Raised when the operation cannot complete.
    """
    reader = table.reader
    encode = JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode
    rows: list[object] = []
    document: dict[str, object] = {
        "filename": table.request.key,
        "header": _header(reader.specification.fields, by_name=False),
        "data": rows,
    }
    remaining = limit - len(encode([document]).encode())
    reserve = len(f',"preview_total":{reader.table_rows}')
    sampled = 0
    for values in reader.iter_values():
        remaining -= len(encode(values).encode()) + bool(rows)
        if remaining < 0:
            break
        rows.append(values)
        if remaining >= reserve:
            sampled = len(rows)
    if remaining < 0:
        if not bool(sampled):
            raise DatExportError(
                "Table header or first row exceeds preview limit. No partial rows shown."
            )
        document["preview_total"] = reader.table_rows
        del rows[sampled:]
    return encode([document])


def write_tables(write: Write, tables: Iterable[LoadedTable], options: JsonOptions) -> int:
    line = "" if options.compact else "\n    "
    indent = "" if options.compact else "\n        "
    colon = ":" if options.compact else ": "
    encoder = JSONEncoder(
        ensure_ascii=options.ascii,
        allow_nan=False,
        indent=None if options.compact else 4,
        separators=(",", colon),
    )

    def field(name: str, value: object, prefix: str = ",") -> None:
        _write(write, f'{prefix}{indent}"{name}"{colon}')
        _write(write, encoder.encode(value).replace("\n", indent))

    count = 0
    for table in tables:
        reader = table.reader
        spec = reader.specification
        _write(write, "[" if not bool(count) else ",")
        field("filename", table.request.key, line + "{")
        field("header", _header(spec.fields, by_name=options.objects))
        _write(write, f',{indent}"data"{colon}')
        _write_rows(write, encoder, reader, by_name=options.objects)
        if options.virtual_fields:
            field("virtual_header", _header(spec.virtual_fields, by_name=options.objects))
        if options.record_length:
            field("record_length", reader.table_record_length)
        _write(write, line + "}")
        count += 1
        reader.release_rows()
    end = "]" if options.compact else "\n]"
    _write(write, end if bool(count) else "[]")
    return count
