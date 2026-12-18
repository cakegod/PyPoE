"""Batching must leave the public JSON shape, escaping and indentation unchanged."""

import json
from io import StringIO

import pytest

from PyPoE.game.formats.dat import DatRecord, Table
from PyPoE.game.schemas.fields import Alias, Field, Specification, TableSpec
from PyPoE.table_export.json import _BATCH_ROWS, JsonOptions, write_tables
from PyPoE.table_export.plan import LoadedTable, TableRequest


@pytest.mark.parametrize("by_name", [False, True])
@pytest.mark.parametrize("ascii_only", [False, True])
@pytest.mark.parametrize("compact", [False, True])
def test_json_matches_standard_encoder_across_batches(
    by_name: bool, ascii_only: bool, compact: bool
) -> None:
    field = Field("ref|string", name="Name")
    alias = Alias("Title", "Name")
    layout = TableSpec([field], [alias])
    output = StringIO()
    tables: list[LoadedTable] = []
    expected: list[dict[str, object]] = []
    for size in (0, 1, _BATCH_ROWS, _BATCH_ROWS + 1):
        name = f"Rows{size}.dat"
        reader = Table(name, specification=Specification(2, {name: layout}))
        rows: list[object] = []
        for i in range(size):
            text = f'"波" \\ {i}\nÅ'
            row = DatRecord(reader, i)
            _ = row.append(text)
            _ = reader.table_data.append(row)
            _ = rows.append({"Name": text} if by_name else [text])
        _ = tables.append(LoadedTable(TableRequest(name, name), reader))
        header = {"name": "Name", "rowid": 0, **field.as_dict()}
        virtual = {"name": "Title", "rowid": 0, **alias.as_dict()}
        _ = expected.append(
            {
                "filename": name,
                "header": {"Name": header} if by_name else [header],
                "data": rows,
                "virtual_header": {"Title": virtual} if by_name else [virtual],
                "record_length": 0,
            }
        )
    args = JsonOptions(
        ascii=ascii_only,
        objects=by_name,
        compact=compact,
        virtual_fields=True,
        record_length=True,
    )
    assert write_tables(output.write, tables, args) == len(tables)
    assert output.getvalue() == json.dumps(
        expected,
        ensure_ascii=ascii_only,
        indent=None if compact else 4,
        separators=(",", ":") if compact else None,
    )
