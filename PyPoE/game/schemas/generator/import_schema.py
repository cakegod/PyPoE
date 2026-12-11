"""
Generates :py:mod:`PyPoE.game.schemas.poe1.generated` from
https://github.com/poe-tool-dev/dat-schema.
"""

import json
import os
import urllib.request
from argparse import ArgumentParser, BooleanOptionalAction, Namespace, RawDescriptionHelpFormatter
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from types import SimpleNamespace
from urllib.parse import urlsplit

from PyPoE.game import constants
from PyPoE.game import schemas as specification
from PyPoE.game.schemas.fields import FieldType, TableName, VirtualField
from PyPoE.game.schemas.generator.column_names import UnknownColumnNameGenerator, common_aliases
from PyPoE.game.schemas.generator.custom_attributes import CustomizedField, custom_attributes
from PyPoE.game.schemas.generator.virtual_fields import virtual_fields_mappings

SCHEMA_URL = "https://github.com/poe-tool-dev/dat-schema/releases/download/latest/schema.min.json"
DESTINATION = os.path.join(os.path.dirname(__file__), "..", "poe1", "generated.py")
DESTINATION2 = os.path.join(os.path.dirname(__file__), "..", "poe2.py")


def main() -> None:
    parser = ArgumentParser(prog="pypoe_schema_import", description="Generate a DAT schema module.")
    add_arguments(parser)
    generate(parser.parse_args())


def add_arguments(parser: ArgumentParser, *, require_output: bool = False) -> None:
    parser.formatter_class = RawDescriptionHelpFormatter
    parser.epilog = f"Example:\n  {parser.prog} --poe2 --schema-file schema.json --output poe2.py"
    parser.add_argument(
        "--schema-file", "-f", help="Read a local JSON schema instead of downloading it"
    )
    parser.add_argument(
        "--schema-url",
        "-u",
        default=SCHEMA_URL,
        help="Defaults to the latest schema from poe-tool-dev/dat-schema",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=require_output,
        help="Output Python module"
        if require_output
        else f"Default: {DESTINATION} or {DESTINATION2}",
    )
    parser.add_argument(
        "--adapt-version",
        "-a",
        nargs="*",
        choices=[k.name.lower() for k in virtual_fields_mappings],
        default=[],
        help="Adapt the input schema to be compatible with another spec",
    )
    parser.add_argument(
        "--poe2", action=BooleanOptionalAction, help="Use the PoE 2 schema (default: PoE 1)"
    )


def generate(args: Namespace) -> None:

    sequel = 2 if args.poe2 else 1
    if args.schema_file:
        schema_json = _read_dat_schema_local(args.schema_file)
    else:
        schema_json = _read_latest_dat_schema_release(args.schema_url)
    input_spec = _load_dat_schema_tables(schema_json, sequel)

    virtual_fields: defaultdict[str, dict[str, VirtualField]] = defaultdict(dict)

    for version in args.adapt_version:
        _adapt_to_spec(constants.VERSION[version.upper()], input_spec, virtual_fields)

    output_spec = _convert_tables(input_spec, virtual_fields, sequel)
    _write_spec(output_spec, args.output or (DESTINATION2 if args.poe2 else DESTINATION))


def _read_latest_dat_schema_release(url: str) -> str:
    if urlsplit(url).scheme not in {"http", "https"}:
        raise ValueError("Schema URL must use HTTP or HTTPS; use --schema-file for local files")
    with urllib.request.urlopen(url) as response:  # noqa: S310 - Scheme validated above.
        return response.read().decode()


def _read_dat_schema_local(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _load_dat_schema_tables(schema_json: str, sequel: int) -> list[SimpleNamespace]:
    data = json.loads(schema_json, object_hook=lambda d: SimpleNamespace(**d))
    tables: list[SimpleNamespace] = data.tables
    return sorted(
        filter(lambda v: v.validFor & sequel, tables),
        key=lambda table: table.name,
    )


def _convert_tables(
    tables: Sequence[SimpleNamespace],
    virtual_fields: Mapping[str, dict[str, VirtualField]],
    sequel: int,
) -> str:
    spec = ""
    converted_tables = [_convert_table(table, virtual_fields.get(table.name)) for table in tables]
    with open(os.path.join(os.path.dirname(__file__), "template.py")) as f:
        f.readline()
        for line in f:
            if line == "        # <specification>\n":
                spec += "".join(converted_tables)
            else:
                spec += line.replace("0,  # <version>", f"{sequel},")
    return spec


def _convert_table(
    table: SimpleNamespace, virtual_fields: Mapping[str, VirtualField] | None
) -> str:
    table_name = f"{table.name}.dat"
    spec = f'        "{table_name}": TableSpec(\n'

    spec += _convert_columns(table_name, table.columns)

    if virtual_fields:
        spec += _convert_virtual_fields(virtual_fields.values())

    spec += "        ),\n"
    return spec


def _convert_columns(table_name: TableName, columns: Sequence[SimpleNamespace]) -> str:
    spec = "            fields=(\n"
    column_name_generator = UnknownColumnNameGenerator()
    for column in columns:
        spec += _convert_column(table_name, column, column_name_generator)
    spec += "            ),\n"
    return spec


def _convert_column(
    table_name: TableName, column: SimpleNamespace, name_generator: UnknownColumnNameGenerator
) -> str:
    column_name = column.name if column.name else name_generator.next_name(column)

    if column.interval:
        copy = SimpleNamespace(**column.__dict__)
        copy.name = column_name.removesuffix("Value") + "Min"
        copy.interval = False
        spec = _convert_column(table_name, copy, name_generator)
        copy.name = column_name.removesuffix("Value") + "Max"
        return spec + _convert_column(table_name, copy, name_generator)

    column_type = _convert_column_type(column)
    if table_name in custom_attributes and column_name in custom_attributes[table_name]:
        custom_attribute = custom_attributes[table_name][column_name]
    else:
        custom_attribute = CustomizedField()

    spec = "                Field(\n"
    spec += f'                    name="{column_name}",\n'
    spec += f'                    type="{column_type}",\n'
    if column.references and not column.type == "enumrow":
        spec += f'                    key="{column.references.table}.dat",\n'
        key_column = getattr(column.references, "column", None)
        if key_column:
            spec += f'                    key_id="{key_column}",\n'
    if column.unique:
        spec += "                    unique=True,\n"
    if custom_attribute.enum:
        spec += f'                    enum="{custom_attribute.enum}",\n'
    if column.file:
        spec += "                    file_path=True,\n"
        spec += f'                    file_ext="{column.file}",\n'
    elif column.files:
        spec += "                    file_path=True,\n"
        spec += f'                    file_ext="{", ".join(column.files)}",\n'
    if column.description:
        description = column.description.replace('"', "'")
        spec += f'                    description="{description}",\n'
    spec += "                ),\n"
    return spec


def _convert_column_type(column: SimpleNamespace) -> FieldType:
    if column.type == "array":
        return "ref|list|byte"
    elif column.array:
        return "ref|list|" + _TYPE_MAP[column.type]
    else:
        return _TYPE_MAP[column.type]


_TYPE_MAP: dict[str, FieldType] = {
    "bool": "bool",
    "string": "ref|string",
    "i8": "byte",
    "i16": "short",
    "i32": "int",
    "i64": "long",
    "u8": "ubyte",
    "u16": "ushort",
    "u32": "uint",
    "u64": "ulong",
    "f32": "float",
    "f64": "double",
    "foreignrow": "ref|out",
    "row": "ref|generic",
    "enumrow": "int",
}


def _adapt_to_spec(
    version: constants.VERSION,
    schema: Sequence[SimpleNamespace],
    virtual_fields: Mapping[str, dict[str, VirtualField]],
) -> None:
    spec = specification.load(version=version)
    # Naively map names for now, could validate that column types are compatible
    source: dict[str, list[str]] = {
        table.name: [col.name for col in table.columns if col.name] for table in schema
    }

    for table, fields in virtual_fields_mappings[version].items():
        for field in fields:
            virtual_fields[table][field.name] = field

    for table, file in spec.items():
        table = table.removesuffix(".dat")
        if table not in source:
            continue
        for name in file.fields:
            if name not in virtual_fields[table] and name not in source[table]:
                for mapped in common_aliases(name):
                    if mapped not in virtual_fields[table] and mapped in source[table]:
                        virtual_fields[table][name] = VirtualField(name, (mapped,), alias=True)

        for name, field in file.virtual_fields.items():
            if name not in virtual_fields[table] and name not in source[table]:
                virtual_fields[table][name] = field


def _convert_virtual_fields(fields: Iterable[VirtualField]) -> str:
    spec = "            virtual_fields=(\n"
    for field in fields:
        spec += "                VirtualField(\n"
        spec += f'                    name="{field.name}",\n'
        field_names = (
            f'"{field.fields[0]}",'
            if len(field.fields) == 1
            else (
                '\n                        "'
                + '",\n                        "'.join(field.fields)
                + '",\n                    '
            )
        )
        spec += f"                    fields=({field_names}),\n"
        if field.zip:
            spec += "                    zip=True,\n"
        if field.alias:
            spec += "                    alias=True,\n"
        spec += "                ),\n"
    spec += "            ),\n"
    return spec


def _write_spec(spec: str, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(spec)


if __name__ == "__main__":
    main()
