"""Ordered layouts for Path of Exile DAT tables.

A DAT starts with a row count, then fixed-width rows. Eight 0xBB bytes
mark the start of the variable data. String and list pointers are relative
to that marker. Field order determines byte offsets, including unnamed
columns. Virtual fields derive values without consuming any bytes.

Use CamelCase names. Suffix foreign keys with Key or Keys and group related
values with a common prefix, e.g. SpawnWeight_TagsKeys and SpawnWeight_Values.
For unknown columns, use a numbered Flag, Key, Keys, Data or Unknown.
"""

from collections import UserDict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from enum import StrEnum
from functools import cached_property, lru_cache
from types import MappingProxyType, ModuleType
from typing import Literal, TypeAlias, TypedDict, TypeVar, cast, final, overload

from PyPoE.game import constants
from PyPoE.game.constants.shared import NumericEnumMeta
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
    """Whether the given type points at a list, e.g. ``ref|list|ulong``.

    Returns:
        The computed value.
    """
    return field_type.startswith(LIST_TYPE_PREFIX)


_INTEGER_KEYS = frozenset(
    [
        "byte",
        "ubyte",
        "short",
        "ushort",
        "int",
        "uint",
        "long",
        "ulong",
        "ref|generic",
        "ref|out",
        "ref|self",
    ]
)

Game: TypeAlias = Literal[1, 2]
_Column = TypeVar("_Column", "Field", "VirtualField")


def _schema_game(value: object) -> Game:
    if type(value) is not int or value not in {1, 2}:
        msg = f"Unknown schema game: {value!r}"
        raise ValueError(msg)
    return 1 if value == 1 else 2


class Specification(UserDict[FieldKey, "TableSpec"]):
    """The schema for a set of tables."""

    sequel: Game
    constants: ModuleType
    poe2_patch: tuple[int, ...] | None = None

    def __init__(
        self,
        sequel: int,
        source: Mapping[FieldKey, "TableSpec"]
        | Iterable[tuple[FieldKey, "TableSpec"]]
        | None = None,
        **kwargs: "TableSpec",
    ) -> None:
        self.sequel = _schema_game(sequel)
        self.constants = constants.sequel(self.sequel)
        super().__init__()
        if source is not None:
            self.update(source)
        self.update(kwargs)

    @staticmethod
    def _validate_key_options(path: str, field: "Field") -> None:
        errors = SpecificationError.ERRORS
        if type(field.key_offset) is not int:
            raise SpecificationError(
                errors.INVALID_ARGUMENT_COMBINATION, f"{path}: key_offset must be an integer"
            )
        if (field.key_id is not None or field.key_offset) and not field.key:
            raise SpecificationError(
                errors.INVALID_ARGUMENT_COMBINATION,
                f"{path}: key_id and key_offset require a target table",
            )
        if field.key_id is not None and field.key_offset:
            raise SpecificationError(
                errors.INVALID_ARGUMENT_COMBINATION,
                f"{path}: choose either key_id or key_offset",
            )

    def _target_type(self, path: str, field: "Field") -> str | None:
        errors = SpecificationError.ERRORS
        target_type = "int"
        if field.key is not None:
            if field.enum is not None:
                raise SpecificationError(
                    errors.INVALID_ARGUMENT_COMBINATION, f"{path}: choose either key or enum"
                )
            target = self.get(field.key)
            if target is None:
                raise SpecificationError(
                    errors.INVALID_FOREIGN_KEY_FILE,
                    f"{path}->key: {field.key} is not in specification",
                )
            if field.key_id is not None:
                column = target.fields.get(field.key_id)
                if column is None:
                    raise SpecificationError(
                        errors.INVALID_FOREIGN_KEY_ID,
                        f"{path}->key_id: {field.key}->{field.key_id} not in specification",
                    )
                target_type = column.type
        elif field.enum is None:
            return None
        elif not isinstance(getattr(self.constants, field.enum, None), NumericEnumMeta):
            raise SpecificationError(
                errors.INVALID_ENUM_NAME, f"{path}->enum: unknown enum {field.enum!r}"
            )
        return target_type

    def validate_relation(self, table_name: str, field: "Field") -> None:
        """A reference must address a row number or a compatible named key.

        Raises:
            SpecificationError: Raised when the operation cannot complete.
        """
        path = f"{table_name}->{field.name}"
        self._validate_key_options(path, field)
        target_type = self._target_type(path, field)
        if target_type is None:
            return
        source = field.type.removeprefix("ref|list|")
        if source == target_type == "ref|string":
            return
        if source not in _INTEGER_KEYS or target_type not in _INTEGER_KEYS:
            raise SpecificationError(
                SpecificationError.ERRORS.INVALID_ARGUMENT_COMBINATION,
                f"{path}: incompatible key types {source} and {target_type}",
            )

    def validate(self) -> None:
        """Check all references once every table is available.

        Raises:
            SpecificationError: Raised when the operation cannot complete.
        """
        errors = SpecificationError.ERRORS
        for table_name, table in self.items():
            for field in table.fields.values():
                self.validate_relation(table_name, field)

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
                    if virtual.zip and _invalid_zip_input(table, key, source):
                        raise SpecificationError(
                            errors.VIRTUAL_KEY_INVALID_DATA_TYPE,
                            f"{path}->zip: {key!r} must be a list or a scalar group",
                        )

    def layout_digest(self) -> str:
        """Fingerprint physical fields in disk order, including reference metadata.

        Returns:
            The computed value.
        """
        import json
        from hashlib import sha256

        layout = {name: table.physical_layout() for name, table in self.items()}
        return sha256(json.dumps(layout).encode()).hexdigest()

    def as_dict(self) -> dict[FieldKey, dict[str, object]]:
        return {name: table.as_dict() for name, table in self.items()}


ColumnLayout: TypeAlias = tuple[str, ...] | tuple[str, *tuple[str, ...], Mapping[str, object]]


_MIN_GROUP_LENGTH = 2


class _FieldOptions(TypedDict, total=False):
    key: FieldKey | None
    key_id: FieldName | None
    key_offset: int
    enum: str | None
    unique: bool
    file_path: bool
    file_ext: str | None
    display: str | None
    display_type: str | None
    description: str | None


def _invalid_zip_input(table: "TableSpec", key: str, source: "Field | None") -> bool:
    if source is not None:
        return not is_list_field_type(source.type)
    return not table.is_scalar_group(key)


def _is_stale_edit(
    groups: "tuple[ColumnLayout, ...] | Mapping[str, Field]",
    start: int,
    end: int,
    expected: tuple[ColumnLayout, ...],
) -> bool:
    if not isinstance(groups, tuple):
        return True
    return (
        start < 0
        or end > len(groups)
        or groups[start:end] != expected
        or (not expected and bool(groups))
    )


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

    Returns:
        The computed value.
    """
    return TableSpec(virtual_fields=virtual_fields, layout=layout)


@final
class TableSpec:
    """Physical fields in disk order, followed by derived fields.

    Column dictionaries act as ordered sets. The columns view hides intermediate
    fields, while columns_zip only hides inputs to zipped fields.
    """

    @overload
    def __init__(
        self,
        fields: Sequence["Field"] | None = None,
        virtual_fields: Sequence["VirtualField"] | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        fields: None = None,
        virtual_fields: Sequence["VirtualField"] | None = None,
        *,
        layout: tuple[ColumnLayout, ...],
    ) -> None: ...

    def __init__(
        self,
        fields: Sequence["Field"] | None = None,
        virtual_fields: Sequence["VirtualField"] | None = None,
        *,
        layout: tuple[ColumnLayout, ...] | None = None,
    ) -> None:
        self._virtual = tuple(virtual_fields or ())
        if layout is not None and fields is not None:
            msg = "Specify fields or layout, not both"
            raise ValueError(msg)
        self._physical: tuple[ColumnLayout, ...] | Mapping[str, Field] = (
            layout if layout is not None else self._named(fields or ())
        )

    def replace_groups(
        self,
        start: int,
        expected: tuple[ColumnLayout, ...],
        replacement: tuple[ColumnLayout, ...],
    ) -> "TableSpec":
        """Apply a generated historical edit only to the exact unexpanded groups.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        groups = self._physical
        end = start + len(expected)
        if not isinstance(groups, tuple) or _is_stale_edit(groups, start, end, expected):
            msg = f"Stale schema edit at group {start}: expected {expected!r}"
            raise ValueError(msg)
        layout = groups[:start] + replacement + groups[end:]
        return TableSpec(virtual_fields=self._virtual, layout=layout)

    @cached_property
    def virtual_fields(self) -> Mapping[str, "VirtualField"]:
        return self._named(self._virtual)

    def is_scalar_group(self, name: str) -> bool:
        """Whether a virtual group names only fixed-width scalar columns.

        Returns:
            The computed value.
        """
        virtual = self.virtual_fields.get(name)
        if virtual is None or virtual.mode != "group":
            return False
        return all(
            (field := self.fields.get(column)) is not None and not is_list_field_type(field.type)
            for column in virtual.fields
        )

    def aliases(self, table_name: str) -> dict[str, str]:
        """Resolve single-column aliases in dependency order, independent of declaration order.

        Returns:
            The computed value.

        Raises:
            SpecificationError: Raised when the operation cannot complete.
        """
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
        resolved: dict[str, str] = {}
        try:
            for name in order.static_order():
                field = self.virtual_fields.get(name)
                if field and (target := field.target):
                    resolved[name] = resolved.get(target, target)
        except CycleError as exc:
            cycle = cast("Iterable[str]", exc.args[1])
            raise SpecificationError(
                SpecificationError.ERRORS.VIRTUAL_KEY_INVALID_KEY,
                f"{table_name}: virtual field cycle {' -> '.join(cycle)}",
            ) from exc
        return resolved

    @staticmethod
    def _named(fields: Iterable[_Column]) -> Mapping[str, _Column]:
        result: dict[str, _Column] = {}
        for field in fields:
            if not field.name:
                msg = "Every field in a table definition must have a name."
                raise ValueError(msg)
            if field.name in result:
                msg = f"Field names must be unique within each table definition: {field.name!r}"
                raise ValueError(msg)
            result[field.name] = field
        return MappingProxyType(result)

    @property
    def fields(self) -> Mapping[str, "Field"]:
        physical = self._physical
        if isinstance(physical, tuple):
            self._physical = physical = self._named(self._expand(physical))
        return physical

    @staticmethod
    def _expand(layout: tuple[ColumnLayout, ...]) -> Iterable["Field"]:
        for group in layout:
            raw = cast("tuple[object, ...]", group)
            if len(raw) < _MIN_GROUP_LENGTH or not isinstance(raw[0], str):
                msg = "Every column group needs a type and at least one name"
                raise ValueError(msg)
            kind = raw[0]
            rest = raw[1:]
            key: str | None = None
            options: _FieldOptions | None = None
            unique = kind == "unique_ref"
            if kind in {"ref", "refs", "unique_ref"}:
                target = rest[0]
                if not isinstance(target, str) or not target:
                    msg = "A reference needs a target table"
                    raise ValueError(msg)
                names: tuple[object, ...] = rest[1:] or rest
                key = target + ".dat"
                kind = "ref|list|ref|out" if kind == "refs" else "ref|out"
            elif not isinstance(rest[-1], str):
                names = rest[:-1]
                raw_options = rest[-1]
                if not names or not isinstance(raw_options, Mapping):
                    msg = "Expected column names followed by metadata"
                    raise ValueError(msg)
                options = cast("_FieldOptions", raw_options)
            else:
                names = rest
            for name in names:
                if not isinstance(name, str):
                    msg = "Column metadata must follow the names"
                    raise TypeError(msg)
                if options:
                    yield Field(kind, name=name, **options)
                else:
                    yield _column(kind, name, key, unique=unique)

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
                    if key in columns:
                        del columns[key]
        return columns

    @cached_property
    def columns(self) -> dict[str, None]:
        return self._visible(zip_only=False)

    @cached_property
    def columns_zip(self) -> dict[str, None]:
        return self._visible(zip_only=True)

    def physical_layout(self) -> dict[str, dict[str, object]]:
        return {name: field.as_dict() for name, field in self.fields.items()}

    def as_dict(self) -> dict[str, object]:
        return {
            "fields": self.physical_layout(),
            "virtual_fields": {
                name: field.as_dict() for name, field in self.virtual_fields.items()
            },
            "columns": self.columns,
            "columns_all": self.columns_all,
            "columns_data": self.columns_data,
            "columns_unique": self.columns_unique,
            "columns_zip": self.columns_zip,
        }


@dataclass(frozen=True, slots=True, eq=False)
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
            object.__setattr__(
                self, "display_type", "{0:.6f}" if self.type == FieldKind.FLOAT else "{0}"
            )

    def as_dict(self) -> dict[str, object]:
        """The containing table already supplies the field name.

        Returns:
            The computed value.
        """
        return {name: getattr(self, name) for name in _FIELD_OPTIONS}


@lru_cache(maxsize=1024)
def _column(kind: str, name: str, key: str | None, *, unique: bool) -> Field:
    """Common generated fields are immutable and can be shared across tables.

    Returns:
        The computed value.
    """
    return Field(kind, name=name, key=key, unique=unique)


_FIELD_OPTIONS = tuple(f.name for f in fields(Field) if f.name != "name")


@dataclass(frozen=True, slots=True, init=False)
class VirtualField:
    """One derived operation with immutable, ordered inputs."""

    name: str
    fields: tuple[str, ...]
    mode: Literal["group", "zip", "alias"]

    @overload
    def __init__(
        self,
        name: str,
        fields: Sequence[str],
        *,
        zip: bool = False,
        alias: Literal[False] = False,
    ) -> None: ...

    @overload
    def __init__(
        self,
        name: str,
        fields: Sequence[str],
        *,
        zip: Literal[False] = False,
        alias: bool = False,
    ) -> None: ...

    def __init__(self, name: str, fields: Sequence[str], **options: bool) -> None:
        zip_ = options.pop("zip", False)
        alias = options.pop("alias", False)
        if options:
            unexpected = next(iter(options))
            msg = f"{name}: unexpected keyword argument {unexpected!r}"
            raise TypeError(msg)
        if zip_ and alias:
            msg = f"{name}: a virtual field cannot be both an alias and a zip"
            raise ValueError(msg)
        if isinstance(fields, str):
            msg = f"{name}: expected a sequence of column names"
            raise TypeError(msg)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "fields", tuple(fields))
        object.__setattr__(self, "mode", "alias" if alias else "zip" if zip_ else "group")

    @property
    def target(self) -> str | None:
        return self.fields[0] if self.alias and len(self.fields) == 1 else None

    @property
    def zip(self) -> bool:
        return self.mode == "zip"

    @property
    def alias(self) -> bool:
        return self.mode == "alias"

    def as_dict(self) -> dict[str, object]:
        return {"name": self.name, "fields": self.fields, "zip": self.zip, "alias": self.alias}


@final
class Alias(VirtualField):
    """Another name for one column."""

    __slots__ = ()

    def __init__(self, name: str, target: str) -> None:
        super().__init__(name, (target,), alias=True)


@final
class Zip(VirtualField):
    """Virtual field that zips the values of multiple list fields together."""

    __slots__ = ()

    def __init__(self, name: str, fields: Sequence[str]) -> None:
        super().__init__(name, fields, zip=True)
