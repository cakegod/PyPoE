"""
.dat export to JSON

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/dat/parsers/json.py                           |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

.dat export to JSON

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import argparse
from json import JSONEncoder

# self
from PyPoE.cli.core import console
from PyPoE.cli.exporter.dat.handler import DatExportHandler
from PyPoE.cli.files import atomic_output

# =============================================================================
# Globals
# =============================================================================

__all__ = ["JSONExportHandler"]

# =============================================================================
# Classes
# =============================================================================


class JSONExportHandler(DatExportHandler):
    def __init__(self, sub_parser):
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

    def handle(self, args):
        console(f'Dumping data to "{args.target}"...')
        encoding = "ascii" if args.ascii else "utf-8"
        with atomic_output(args.target, encoding=encoding) as output:
            write_json(output, self.read_tables(args), args)
        console("Done.")


def _header(fields, object_format):
    columns = [
        {"name": name, "rowid": index, **field.as_dict()}
        for index, (name, field) in enumerate(fields.items())
    ]
    if object_format:
        return {column["name"]: column for column in columns}
    return columns


def table_document(name, reader, args):
    """Convert one table without materializing the full game's specification."""
    spec = reader.specification
    rows = reader.table_data
    if args.use_object_format:
        rows = [dict(zip(reader.columns_data, row, strict=True)) for row in rows]
    document = {
        "filename": name,
        "header": _header(spec.fields, args.use_object_format),
        "data": rows,
    }
    if args.include_virtual_fields:
        document["virtual_header"] = _header(spec.virtual_fields, args.use_object_format)
    if args.include_record_length:
        document["record_length"] = reader.table_record_length
    return document


def write_json(output, tables, args):
    """Stream tables in the original array format, retaining one table at a time."""
    output.write("[")
    separator = ""
    for name, reader in tables:
        output.write(separator + "\n    ")
        document = table_document(name, reader, args)
        for chunk in JSONEncoder(ensure_ascii=args.ascii, indent=4).iterencode(document):
            output.write(chunk.replace("\n", "\n    "))
        separator = ","
    if separator:
        output.write("\n")
    output.write("]")
