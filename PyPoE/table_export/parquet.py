"""Export physical DAT columns and row IDs to one Parquet file per table."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from PyPoE.game.formats.dat import Cast, CastType, Table
from PyPoE.support.atomic import atomic_output
from PyPoE.table_export.plan import DatExportError

if TYPE_CHECKING:
    from pyarrow import DataType

_BATCH_ROWS = 16_384


@lru_cache(maxsize=128)
def _arrow_type(cell: Cast) -> DataType:
    import pyarrow as pa

    if cell.kind is CastType.VALUE:
        # The first code after '<' is the value. Foreign IDs have trailing padding.
        return pa.from_numpy_dtype(cell.layout.format[1])
    if cell.kind is CastType.STRING:
        return pa.string()
    if cell.target is None:
        msg = "Missing pointer target in DAT layout"
        raise DatExportError(msg)
    target = _arrow_type(cell.target)
    return pa.list_(target) if cell.kind is CastType.LIST else target


def write_table(target: Path, reader: Table) -> None:
    import pyarrow as pa
    from pyarrow import parquet

    fields = reader.specification.fields
    if "_rowid" in fields:
        msg = f"{reader.file_name}: _rowid is reserved in Parquet exports"
        raise DatExportError(msg)
    schema = pa.schema(
        [pa.field("_rowid", pa.int64(), nullable=False)]
        + [pa.field(name, _arrow_type(reader.column_cast(name))) for name in fields]
    )
    with atomic_output(target) as temporary:
        with parquet.ParquetWriter(temporary, schema, compression="zstd") as writer:
            for start in range(0, len(reader.table_data), _BATCH_ROWS):
                rows = reader.table_data[start : start + _BATCH_ROWS]
                columns = [pa.array(range(start, start + len(rows)), type=pa.int64())]
                columns.extend(
                    pa.array(values, type=field.type)
                    for field, values in zip(list(schema)[1:], zip(*rows, strict=True), strict=True)
                )
                writer.write_batch(pa.RecordBatch.from_arrays(columns, schema=schema))
