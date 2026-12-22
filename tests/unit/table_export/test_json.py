"""Batching must leave the public JSON shape, escaping and indentation unchanged."""

import json
from io import StringIO

import pytest

from pypoe.game.formats.dat import DatRecord, Table
from pypoe.game.schemas.fields import Alias, Field, Specification, TableSpec
from pypoe.table_export.json import BATCH_ROWS, JsonOptions, write_tables
from pypoe.table_export.plan import LoadedTable, TableRequest
lazy from tests._native import Native


def _table_case(size: int, *, by_name: bool) -> tuple[LoadedTable, dict[str, object]]:
    field = Field("ref|string", name="Name")
    alias = Alias("Title", "Name")
    layout = TableSpec([field], [alias])
    name = f"Rows{size}.dat"
    reader = Table(name, specification=Specification(2, {name: layout}))
    rows: list[object] = []
    for i in range(size):
        text = f'"波" \\ {i}\nÅ'
        row = DatRecord(reader, i)
        row.append(text)
        reader.table_data.append(row)
        rows.append({"Name": text} if by_name else [text])
    header = {"name": "Name", "rowid": 0, **field.as_dict()}
    virtual = {"name": "Title", "rowid": 0, **alias.as_dict()}
    return LoadedTable(TableRequest(name, name), reader), {
        "filename": name,
        "header": {"Name": header} if by_name else [header],
        "data": rows,
        "virtual_header": {"Title": virtual} if by_name else [virtual],
        "record_length": 0,
    }


@pytest.mark.parametrize("by_name", [False, True])
@pytest.mark.parametrize("ascii_only", [False, True])
@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.shared_native
def test_json_matches_standard_encoder_across_batches(
    native: Native | None, by_name: int, ascii_only: int, compact: int
) -> None:
    named = bool(by_name)
    ascii_output = bool(ascii_only)
    compact_output = bool(compact)
    cases = [_table_case(size, by_name=named) for size in (0, 1, BATCH_ROWS, BATCH_ROWS + 1)]
    tables = [table for table, _ in cases]
    expected = [document for _, document in cases]
    output = StringIO()
    options = JsonOptions(
        ascii=ascii_output,
        objects=named,
        compact=compact_output,
        virtual_fields=True,
        record_length=True,
    )
    assert write_tables(output.write, tables, options) == len(tables)
    assert output.getvalue() == json.dumps(
        expected,
        ensure_ascii=ascii_output,
        indent=None if compact_output else 4,
        separators=(",", ":") if compact_output else None,
    )
    if native is not None:
        assert (
            native(
                "table.json",
                [[t.request.key, [row[0] for row in t.reader]] for t in tables],
                named,
                ascii_output,
                compact_output,
            )
            == output.getvalue()
        )
