"""Export physical DAT columns and row IDs to one Parquet file per table."""

from __future__ import annotations

from argparse import ArgumentParser, Namespace, _SubParsersAction
from pathlib import Path
from typing import TYPE_CHECKING

from PyPoE.game.formats.dat import DatReader
from PyPoE.support.atomic import atomic_output
from PyPoE.table_export.command import DatExportError, DatExportHandler

if TYPE_CHECKING:
    from pyarrow import DataType

_BATCH_ROWS = 16_384


def _arrow_type(dat_type: str, x64: bool) -> DataType:
    import pyarrow as pa

    if dat_type.startswith("ref|list|"):
        return pa.list_(_arrow_type(dat_type.removeprefix("ref|list|"), x64))
    if dat_type in {"ref|out", "ref|generic", "ref|self"}:
        return pa.uint64() if x64 else pa.uint32()
    dat_type = dat_type.removeprefix("ref|")
    types = {
        "bool": pa.bool_,
        "byte": pa.int8,
        "ubyte": pa.uint8,
        "short": pa.int16,
        "ushort": pa.uint16,
        "int": pa.int32,
        "uint": pa.uint32,
        "long": pa.int64,
        "ulong": pa.uint64,
        "float": pa.float32,
        "double": pa.float64,
        "string": pa.string,
    }
    if dat_type not in types:
        raise DatExportError(f"Unsupported Parquet column type: {dat_type}")
    return types[dat_type]()


def _write_table(target: Path, reader: DatReader) -> None:
    import pyarrow as pa
    import pyarrow.parquet as parquet

    fields = reader.specification.fields
    if "_rowid" in fields:
        raise DatExportError(f"{reader.file_name}: _rowid is reserved in Parquet exports")
    schema = pa.schema(
        [pa.field("_rowid", pa.int64(), nullable=False)]
        + [
            pa.field(name, _arrow_type(fields[name].type, reader.x64))
            for name in reader.specification.columns_data
        ]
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


class ParquetExportHandler(DatExportHandler):
    def __init__(self, sub_parser: _SubParsersAction[ArgumentParser]) -> None:
        parser = sub_parser.add_parser("parquet", help="Export one Parquet file per DAT table")
        parser.add_argument("target", type=Path, help="directory to write the Parquet files into")
        self.add_default_arguments(parser)

    def handle(self, args: Namespace) -> int:
        try:
            import pyarrow.parquet  # noqa: F401 - Check the optional dependency before loading data.
        except ModuleNotFoundError as exc:
            if exc.name != "pyarrow":
                raise
            raise DatExportError(
                'Parquet needs PyArrow. Install PyPoE with the "parquet" extra '
                "(from a checkout: uv sync --locked --extra parquet)."
            ) from exc

        plan = self._plan(args)
        target_dir: Path = args.target.expanduser()
        count = 0
        for table in self._iter_dat_files(plan, self._data_root(args, plan)):
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / Path(table.request.key).with_suffix(".parquet").name
            _write_table(target, table.reader)
            count += 1
        print(f'Wrote {count} Parquet file(s) to "{target_dir}"')
        return 0
