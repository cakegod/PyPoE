""".dat export to JSON

.dat export to JSON
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from json import dump
from pathlib import Path
from typing import NotRequired, TypedDict

from PyPoE.cli.console import Msg, console
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.schemas.fields import Field, VirtualField
from PyPoE.table_export.command import DatExportError, DatExportHandler

__all__ = ["JSONExportHandler"]


ColumnHeader = dict[str, object]
Header = list[ColumnHeader] | dict[str, ColumnHeader]


class JSONTable(TypedDict):
    filename: str
    header: Header
    data: Sequence[DatRecord | dict[str, object]]
    virtual_header: NotRequired[Header]
    record_length: NotRequired[int]


def _header(fields: Mapping[str, Field | VirtualField], by_name: bool) -> Header:
    columns = {
        name: {"name": name, "rowid": index, **field.as_dict()}
        for index, (name, field) in enumerate(fields.items())
    }
    return columns if by_name else list(columns.values())


class JSONExportHandler(DatExportHandler):
    def __init__(self, sub_parser: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
        """

        :type sub_parser: argparse._SubParsersAction
        """
        self.json = sub_parser.add_parser(
            "json",
            help="Export to JSON",
            formatter_class=argparse.RawTextHelpFormatter,
        )
        self.json.add_argument(
            "target",
            type=Path,
            help="target to export to",
        )

        self.json.add_argument(
            "--use-object-format",
            help=(
                "Export files as objects as row and header instead of lists. "
                "Will significantly increase the the size of the export"
            ),
            dest="use_object_format",
            action="store_true",
        )

        self.json.add_argument(
            "--include-virtual-fields",
            help="includes virtual_fields from the spec",
            dest="include_virtual_fields",
            action="store_true",
        )

        self.json.add_argument(
            "--force-ascii-format",
            help=(
                "Will enforce the json file to be written as ascii, escaping "
                "unicode characters using python escapes accordingly"
            ),
            dest="ascii",
            action="store_true",
        )

        self.json.add_argument(
            "--include-record-length",
            help="Save the table record length of a DAT file",
            dest="include_record_length",
            action="store_true",
        )

        self.add_default_arguments(self.json)

    def handle(self, args: argparse.Namespace) -> int:
        try:
            plan = self._plan(args)
            tables = list(self._iter_dat_files(plan))
        except DatExportError as e:
            console(str(e), msg=Msg.error)
            return 1

        with open(args.target, mode="w", encoding="ascii" if args.ascii else "utf-8") as f:
            console("Building data object...")
            out: list[JSONTable] = []
            by_name: bool = args.use_object_format
            for table in tables:
                file_name, reader = table.request.key, table.reader
                spec = reader.specification
                data: Sequence[DatRecord | dict[str, object]]
                if by_name:
                    data = [
                        {name: row[index] for index, name in enumerate(spec.columns_data)}
                        for row in reader.table_data
                    ]
                else:
                    data = reader.table_data

                out_obj: JSONTable = {
                    "filename": file_name,
                    "header": _header(spec.fields, by_name),
                    "data": data,
                }
                if args.include_virtual_fields:
                    out_obj["virtual_header"] = _header(spec.virtual_fields, by_name)
                if args.include_record_length:
                    out_obj["record_length"] = reader.table_record_length
                out.append(out_obj)

            console('Dumping data to "%s"...' % args.target)

            dump(out, f, ensure_ascii=args.ascii, indent=4)

        console("Done.")
        return 0
