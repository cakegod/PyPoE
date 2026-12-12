"""Stream indented or compact JSON in batches of rows."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable, Mapping
from json import JSONEncoder
from pathlib import Path
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile

from PyPoE.cli.console import console
from PyPoE.game.formats.dat import Table
from PyPoE.game.schemas.fields import Field, VirtualField
from PyPoE.support.atomic import atomic_output
from PyPoE.table_export.command import DatExportHandler, LoadedTable

_BATCH_ROWS = 512
Write = Callable[[str], object]


def _header(fields: Mapping[str, Field | VirtualField], by_name: bool) -> object:
    columns = {
        name: {"name": name, "rowid": index, **field.as_dict()}
        for index, (name, field) in enumerate(fields.items())
    }
    return columns if by_name else list(columns.values())


def _write_rows(write: Write, encoder: JSONEncoder, reader: Table, by_name: bool) -> None:
    rows = reader.table_data
    write("[")
    for start in range(0, len(rows), _BATCH_ROWS):
        batch = rows[start : start + _BATCH_ROWS]
        if by_name:
            names = reader.specification.columns_data
            data = [dict(zip(names, row, strict=True)) for row in batch]
        else:
            data = batch
        if start:
            write(",")
        # Strip the outer brackets so batches form a single array.
        body = encoder.encode(data)[1:-1]
        if encoder.indent:
            body = body.removesuffix("\n").replace("\n", "\n        ")
        write(body)
    write("\n        ]" if rows and encoder.indent else "]")


def _write_tables(write: Write, tables: Iterable[LoadedTable], args: argparse.Namespace) -> int:
    line = "" if args.compact else "\n    "
    indent = "" if args.compact else "\n        "
    colon = ":" if args.compact else ": "
    encoder = JSONEncoder(
        ensure_ascii=args.ascii, indent=None if args.compact else 4, separators=(",", colon)
    )

    def field(name: str, value: object, prefix: str = ",") -> None:
        write(f'{prefix}{indent}"{name}"{colon}')
        write(encoder.encode(value).replace("\n", indent))

    count = 0
    for table in tables:
        reader = table.reader
        spec = reader.specification
        write("[" if not count else ",")
        field("filename", table.request.key, line + "{")
        field("header", _header(spec.fields, args.objects))
        write(f',{indent}"data"{colon}')
        _write_rows(write, encoder, reader, args.objects)
        if args.virtual_fields:
            field("virtual_header", _header(spec.virtual_fields, args.objects))
        if args.record_length:
            field("record_length", reader.table_record_length)
        write(line + "}")
        count += 1
        # Drop the row -> table -> rows cycle before reading the next table.
        reader.table_data.clear()
    end = "]" if args.compact else "\n]"
    write(end if count else "[]")
    return count


class JSONExportHandler(DatExportHandler):
    def handle(self, args: argparse.Namespace) -> int:
        plan, root = self._plan(args)
        tables = self._iter_dat_files(plan, root)
        if args.target is None:
            # A missing later table must not leave a partial document on stdout.
            if len(plan.tables) == 1:
                _write_tables(sys.stdout.write, tables, args)
            else:
                with SpooledTemporaryFile(mode="w+", encoding="utf-8", max_size=2**20) as buffer:
                    _write_tables(buffer.write, tables, args)
                    buffer.seek(0)
                    copyfileobj(buffer, sys.stdout)
            print()
        else:
            target: Path = args.target.expanduser()
            target.parent.mkdir(parents=True, exist_ok=True)
            with atomic_output(target) as temporary, temporary.open("w", encoding="utf-8") as file:
                count = _write_tables(file.write, tables, args)
            console(f'Wrote {count} table(s) to "{target}"', raw=True)
        return 0
