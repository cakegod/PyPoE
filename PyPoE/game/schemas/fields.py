"""Ordered layouts for Path of Exile DAT tables.

A DAT starts with a row count, then fixed-width rows. Eight 0xBB bytes
mark the start of the variable data. String and list pointers are relative
to that marker. Field order determines byte offsets, including unnamed
columns. Virtual fields derive values without consuming any bytes.

Use CamelCase names. Suffix foreign keys with Key or Keys and group related
values with a common prefix, e.g. SpawnWeight_TagsKeys and SpawnWeight_Values.
For unknown columns, use a numbered Flag, Key, Keys, Data or Unknown.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from enum import StrEnum
from functools import cached_property, lru_cache
from types import MappingProxyType, ModuleType
from typing import TypeAlias

from PyPoE.game import constants
from PyPoE.game.schemas.errors import SpecificationError

__all__ = [
    "Alias",
    "ColumnLayout",
    "Field",
    "FieldKey",
    "FieldKind",
    "FieldName",
    "FieldType",
    "Specification",
    "TableName",
    "TableSpec",
    "VirtualField",
    "Zip",
    "is_list_field_type",
    "table",
]

FieldType: TypeAlias = str
"""Type of a field; see the type syntax in Field.

Examples are ``"ulong"``, ``"ref|string"`` or ``"ref|list|uint"``.
"""

FieldName: TypeAlias = str
"""Name of a column, either of the field itself or of the referenced column."""

TableName: TypeAlias = str
"""Name of a table in the specification, e.g. ``"WorldAreas.dat"``."""

FieldKey: TypeAlias = TableName
"""Table referenced by a foreign key field, e.g. ``"WorldAreas.dat"``."""


class FieldKind(StrEnum):
    """Individual tokens a FieldType string is made of."""

    BOOL = "bool"
    BYTE = "byte"
    UBYTE = "ubyte"
    SHORT = "short"
    USHORT = "ushort"
    INT = "int"
    UINT = "uint"
    LONG = "long"
    ULONG = "ulong"
    FLOAT = "float"
    DOUBLE = "double"
    STRING = "string"
    REF = "ref"
    LIST = "list"
    OUT = "out"
    GENERIC = "generic"


LIST_TYPE_PREFIX = f"{FieldKind.REF}|{FieldKind.LIST}"
"""Prefix shared by all field types that point at a list in the data section."""


def is_list_field_type(field_type: FieldType) -> bool:
    """Whether the given type points at a list, e.g. ``ref|list|ulong``."""
    return field_type.startswith(LIST_TYPE_PREFIX)


class Specification(dict[FieldKey, "TableSpec"]):
    """The schema for a set of tables."""

    sequel: int
    constants: ModuleType
    poe2_patch: tuple[int, ...] | None = None

    def __init__(
        self,
        sequel: int,
        *args: Mapping[FieldKey, "TableSpec"] | Iterable[tuple[FieldKey, "TableSpec"]],
        **kwargs: "TableSpec",
    ) -> None:
        self.sequel = sequel
        self.constants = constants.sequel(sequel)
        super().__init__(*args, **kwargs)

    def validate(self) -> None:
        """Check all references once every table is available."""
        errors = SpecificationError.ERRORS
        for table_name, table in self.items():
            for name, field in table.fields.items():
                path = f"{table_name}->{name}"
                if field.key:
                    target = self.get(field.key)
                    if target is None:
                        raise SpecificationError(
                            errors.INVALID_FOREIGN_KEY_FILE,
                            f"{path}->key: {field.key} is not in specification",
                        )
                    if field.key_id and field.key_id not in target.fields:
                        raise SpecificationError(
                            errors.INVALID_FOREIGN_KEY_ID,
                            f"{path}->key_id: {field.key}->{field.key_id} not in specification",
                        )
                if field.key and field.enum:
                    raise SpecificationError(
                        errors.INVALID_ARGUMENT_COMBINATION,
                        f"{path}->enum: choose either key or enum",
                    )
                if field.enum and not hasattr(self.constants, field.enum):
                    raise SpecificationError(
                        errors.INVALID_ENUM_NAME, f"{path}->enum: unknown enum {field.enum!r}"
                    )

            aliases = table.aliases(table_name)
            for name, virtual in table.virtual_fields.items():
                path = f"{table_name}->virtual_fields->{name}"
                if not virtual.fields:
                    raise SpecificationError(errors.VIRTUAL_KEY_EMPTY, f"{path}->fields is empty")
                for key in virtual.fields:
                    if key not in table.fields and key not in table.virtual_fields:
                        raise SpecificationError(
                            errors.VIRTUAL_KEY_INVALID_KEY, f"{path}->fields: unknown field {key!r}"
                        )
                    source = table.fields.get(aliases.get(key, key))
                    if virtual.zip and source and not is_list_field_type(source.type):
                        raise SpecificationError(
                            errors.VIRTUAL_KEY_INVALID_DATA_TYPE,
                            f"{path}->zip: {key!r} must be a list",
                        )

    def as_dict(self) -> dict[FieldKey, dict[str, object]]:
        return {name: table.as_dict() for name, table in self.items()}


ColumnLayout: TypeAlias = tuple[str, ...] | tuple[str, *tuple[str, ...], Mapping]


ID = ("ref|string", "Id")
NAME = ("ref|string", "Name")
UNIQUE_ID = ("ref|string", "Id", MappingProxyType({"unique": True}))


# Standalone candidates generated before the literal reference layouts import these.
def ref(target: str, *names: str) -> ColumnLayout:
    return ("ref|out", *names, {"key": target})


def refs(target: str, *names: str) -> ColumnLayout:
    return ("ref|list|ref|out", *names, {"key": target})


def file(extensions: str, *names: str) -> ColumnLayout:
    return ("ref|string", *names, {"file_path": True, "file_ext": extensions})


@lru_cache(maxsize=256)
def numbered(kind: str, prefix: str, count: int, *, start: int = 0) -> ColumnLayout:
    return (kind, *(f"{prefix}{n}" for n in range(start, start + count)))


def table(*layout: ColumnLayout, virtual_fields: Sequence["VirtualField"] = ()) -> "TableSpec":
    """Group consecutive columns of the same type in disk order.

    Use (type, name, ..., optional_metadata) for ordinary columns. A reference
    starts with ref, refs or unique_ref followed by the target table stem.
    Omit its column name only when it matches the target.
    """
    return TableSpec(virtual_fields=virtual_fields, layout=layout)


class TableSpec:
    """Physical fields in disk order, followed by derived fields.

    Column dictionaries act as ordered sets. The columns view hides intermediate
    fields, while columns_zip only hides inputs to zipped fields.
    """

    __slots__ = ("__dict__", "_layout", "_virtual")

    def __init__(
        self,
        fields: Sequence["Field"] | None = None,
        virtual_fields: Sequence["VirtualField"] | None = None,
        *,
        layout: tuple[ColumnLayout, ...] | None = None,
    ) -> None:
        self._virtual = tuple(virtual_fields or ())
        if layout is None:
            self.fields = self._named(fields or ())
        elif fields is not None:
            raise ValueError("Specify fields or layout, not both")
        else:
            self._layout = layout

    @cached_property
    def virtual_fields(self) -> dict[str, "VirtualField"]:
        return {field.name: field for field in self._virtual}

    def aliases(self, table_name: str) -> dict[str, str]:
        """Resolve single-column aliases in dependency order, independent of declaration order."""
        if not self.virtual_fields:
            return {}
        from graphlib import CycleError, TopologicalSorter

        for name in self.virtual_fields:
            if name in self.fields:
                raise SpecificationError(
                    SpecificationError.ERRORS.VIRTUAL_KEY_DUPLICATE,
                    f"{table_name}->virtual_fields->{name} duplicates a physical field",
                )
        order = TopologicalSorter({v.name: v.fields for v in self.virtual_fields.values()})
        resolved = {}
        try:
            for name in order.static_order():
                field = self.virtual_fields.get(name)
                if field and field.alias and not field.zip and len(field.fields) == 1:
                    target = field.fields[0]
                    resolved[name] = resolved.get(target, target)
        except CycleError as exc:
            raise SpecificationError(
                SpecificationError.ERRORS.VIRTUAL_KEY_INVALID_KEY,
                f"{table_name}: virtual field cycle {' -> '.join(exc.args[1])}",
            ) from exc
        return resolved

    @staticmethod
    def _named(fields: Iterable["Field"]) -> dict[str, "Field"]:
        result = {}
        for field in fields:
            if field.name is None:
                raise ValueError("Every field in a table definition must have a name.")
            if field.name in result:
                raise ValueError("Field names must be unique within each table definition.")
            result[field.name] = field
        return result

    @cached_property
    def fields(self) -> dict[str, "Field"]:
        return self._named(self._expand())

    def _expand(self) -> Iterable["Field"]:
        for kind, *names in self._layout:
            if not names or not isinstance(kind, str):
                raise ValueError("Every column group needs a type and at least one name")
            key = options = None
            unique = kind == "unique_ref"
            if kind in ("ref", "refs", "unique_ref"):
                target = names[0]
                if not isinstance(target, str) or not target:
                    raise ValueError("A reference needs a target table")
                names = names[1:] or names
                key = target + ".dat"
                kind = "ref|list|ref|out" if kind == "refs" else "ref|out"
            elif not isinstance(names[-1], str):
                options = names.pop()
                if not names or not isinstance(options, Mapping):
                    raise ValueError("Expected column names followed by metadata")
            for name in names:
                if not isinstance(name, str):
                    raise ValueError("Column metadata must follow the names")
                if key:
                    yield Field(kind, name=name, key=key, unique=unique)
                elif options:
                    yield Field(kind, name=name, **options)
                else:
                    yield Field(kind, name=name)

    # Most tables in a loaded schema are never opened. Derive their ordered
    # column sets only on demand, keeping each view independent of edits to others.
    @cached_property
    def columns_data(self) -> dict[str, None]:
        return dict.fromkeys(self.fields)

    @cached_property
    def columns_unique(self) -> dict[str, None]:
        return dict.fromkeys(name for name, field in self.fields.items() if field.unique)

    @cached_property
    def columns_all(self) -> dict[str, None]:
        return dict.fromkeys((*self.fields, *self.virtual_fields))

    def _visible(self, *, zip_only: bool) -> dict[str, None]:
        columns = dict.fromkeys((*self.fields, *self.virtual_fields))
        for virtual in self.virtual_fields.values():
            if virtual.zip or not zip_only:
                for key in virtual.fields:
                    columns.pop(key, None)
        return columns

    @cached_property
    def columns(self) -> dict[str, None]:
        return self._visible(zip_only=False)

    @cached_property
    def columns_zip(self) -> dict[str, None]:
        return self._visible(zip_only=True)

    def as_dict(self) -> dict[str, object]:
        return {
            "fields": {name: field.as_dict() for name, field in self.fields.items()},
            "virtual_fields": {
                name: field.as_dict() for name, field in self.virtual_fields.items()
            },
            "columns": self.columns,
            "columns_all": self.columns_all,
            "columns_data": self.columns_data,
            "columns_unique": self.columns_unique,
            "columns_zip": self.columns_zip,
        }


@dataclass(slots=True, eq=False)
class Field:
    """A stored column and its optional reference or display metadata.

    Base types are bool, signed or unsigned byte/short/int/long (8/16/32/64
    bits), float and double. Prefix unsigned types with u. A ref|string is a
    pointer to null-terminated UTF-16LE. A ref|list|T stores a count and a
    pointer to values of type T. Pointer width follows the table format.

    A foreign key selects a table, e.g. WorldAreas.dat. By default the value
    identifies a row. Set key_id to look up a named column instead, and
    key_offset for values with a nonzero origin. An enum names a game constant.
    """

    type: FieldType
    key: FieldKey | None = None
    key_id: FieldName | None = None
    key_offset: int = 0
    enum: str | None = None
    unique: bool = False
    file_path: bool = False
    file_ext: str | None = None
    display: str | None = None
    display_type: str | None = None
    description: str | None = None
    name: FieldName | None = None

    def __post_init__(self) -> None:
        if self.display_type is None:
            self.display_type = "{0:.6f}" if self.type == FieldKind.FLOAT else "{0}"

    def as_dict(self) -> dict[str, object]:
        """The containing table already supplies the field name."""
        return {name: getattr(self, name) for name in _FIELD_OPTIONS}


_FIELD_OPTIONS = tuple(f.name for f in fields(Field) if f.name != "name")


class VirtualField:
    """Group columns, zip list columns, or resolve the first non-null alias."""

    __slots__ = ("name", "fields", "zip", "alias")

    def __init__(
        self, name: str, fields: Sequence[str], zip: bool = False, alias: bool = False
    ) -> None:
        self.name = name
        self.fields = tuple(fields)
        self.zip = zip
        self.alias = alias

    def as_dict(self) -> dict[str, object]:
        return {key: getattr(self, key) for key in self.__slots__}


class Alias(VirtualField):
    """Virtual field that resolves to the first non-null value of a single field."""

    def __init__(self, name: str, target: str) -> None:
        super().__init__(name, (target,), alias=True)


class Zip(VirtualField):
    """Virtual field that zips the values of multiple list fields together."""

    def __init__(self, name: str, fields: Sequence[str]) -> None:
        super().__init__(name, fields, zip=True)
