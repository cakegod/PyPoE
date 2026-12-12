"""Read fixed-width DAT rows and resolve pointers, enums and cross-table keys.

Use DatFile for a single table. RelationalReader manages references among
tables and can defer lookups until a record is accessed.

.. autoclass:: DatFile
.. autoclass:: RelationalReader
.. autoclass:: Table
.. autoclass:: DatValue
"""

import struct
import warnings
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from functools import partial
from io import BytesIO
from typing import (
    Literal,
    NamedTuple,
    NewType,
    Protocol,
    TypeAlias,
    TypedDict,
    Union,
    cast,
)

from PyPoE.game.formats.common import AbstractFileReadOnly, ReadBuffer
from PyPoE.game.formats.common.cache import AbstractFileCache
from PyPoE.game.formats.identity import Language, RowId, TableName
from PyPoE.game.formats.table_paths import find_table, table_is_64bit, table_key
from PyPoE.game.schemas.errors import SpecificationError, SpecificationWarning
from PyPoE.game.schemas.fields import Field as SpecField
from PyPoE.game.schemas.fields import (
    FieldName,
    Specification,
    TableSpec,
    is_list_field_type,
)
from PyPoE.game.schemas.poe1 import stable as stable
from PyPoE.support.decorators import doc
from PyPoE.support.mixins import ReprMixin

__all__ = [
    "DAT_FILE_MAGIC_NUMBER",
    "DatFile",
    "DatRecord",
    "IndexResult",
    "RelationalReader",
]

DAT_FILE_MAGIC_NUMBER = b"\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb"

# Domain aliases
# -----------------------------------------------------------------------------
# Row ids, column indexes, offsets and sizes are plain integers, because they
# are used in byte arithmetic all over the reader. The aliases keep track of
# what a given integer means without making that arithmetic unreadable.

ColumnIndex = NewType("ColumnIndex", int)
"""Position of a column within a row; not a lookup."""

ColumnName: TypeAlias = FieldName
"""Name of a column, as defined by the specification of the table."""

RelationColumns: TypeAlias = Mapping[str, Collection[ColumnName]]
"""Source columns to resolve per table, keyed by logical table name."""


class RelationTarget(NamedTuple):
    """Where a foreign key points: table, target column and row offset."""

    table: TableName
    column: ColumnName | None
    offset: int


DataSize: TypeAlias = int
"""Size in bytes."""

DataOffset: TypeAlias = int
"""Byte offset into a dat file."""

DatSeparatorOffset = NewType("DatSeparatorOffset", int)
"""Offset of the DAT magic separator that starts the variable data section."""

# Cell types
# -----------------------------------------------------------------------------

CellValue: TypeAlias = int | float | str | bool | None
"""A single value decoded from a table cell.

``None`` is the sentinel the game writes for missing references; it is not a
value that can be stored in a column.
"""

CellBytes: TypeAlias = bytes
"""A cell that was not decoded; see :attr:`DatValue.is_parsed`."""

DataPointer: TypeAlias = tuple[int, ...]
"""Raw ``(count, offset)`` payload of a list value, as read from the table."""

DatCell: TypeAlias = Union[CellValue, CellBytes, list["DatCell"], "DatRecord", "IndexResult", Enum]
"""A cell as returned by :meth:`DatValue.get_value` and :class:`DatRecord`.

The union covers the values decoded from the file, the lists of
``ref|list|...`` columns and the rows/enum members a :class:`RelationalReader`
substitutes for foreign keys and enum columns.
"""


class CastType(Enum):
    VALUE = auto()
    STRING = auto()
    LIST = auto()
    POINTER = auto()


class Cast(NamedTuple):
    """Fixed-width layout and, for pointers, the layout at the destination."""

    kind: CastType
    layout: struct.Struct
    target: "Cast | None" = None


_SCALARS = {
    "bool": "?",
    "byte": "b",
    "ubyte": "B",
    "short": "h",
    "ushort": "H",
    "int": "i",
    "uint": "I",
    "long": "q",
    "ulong": "Q",
    "float": "f",
    "double": "d",
}
_NULL_VALUES = (-0x1010102, 0xFEFEFEFE, -0x101010101010102, 0xFEFEFEFEFEFEFEFE, 0xFFFFFFFF)


def _column_cast(kind: str, pointer: str) -> Cast:
    """Compile the field once. Foreign row IDs have a second, unused word."""
    if kind in _SCALARS:
        return Cast(CastType.VALUE, struct.Struct("<" + _SCALARS[kind]))
    if kind == "string":
        return Cast(CastType.STRING, struct.Struct("<"))
    if kind in ("ref|generic", "ref|self"):
        return Cast(CastType.VALUE, struct.Struct("<" + pointer))
    if kind == "ref|out":
        padding = "8x" if pointer == "Q" else "4x"
        return Cast(CastType.VALUE, struct.Struct("<" + pointer + padding))
    if kind.startswith("ref|list|"):
        target = _column_cast(kind.removeprefix("ref|list|"), pointer)
        if not target.layout.size:
            raise ValueError("A list of strings requires ref|list|ref|string")
        return Cast(CastType.LIST, struct.Struct("<" + pointer * 2), target)
    if kind.startswith("ref|"):
        target = _column_cast(kind.removeprefix("ref|"), pointer)
        return Cast(CastType.POINTER, struct.Struct("<" + pointer), target)
    raise ValueError(f"Unknown DAT field type {kind!r}")


class ColumnInfo(TypedDict):
    """Layout information of a single column of a table."""

    index: ColumnIndex
    """Position of the column within a row."""
    section: SpecField
    """Specification field the column was read with."""


@dataclass(slots=True, eq=False, repr=False)
class DatValue:
    """A stored value and its location. Comparisons use the dereferenced value.

    A pointer holds a byte offset. A list holds a count and an offset. In both
    cases the target lives in the variable data section and can itself contain
    pointers. Retain the target tree only for readers requesting this metadata.
    """

    value: DatCell | DataPointer = None
    offset: DataOffset | None = None
    size: DataSize | None = None
    parent: Union["DatValue", "Table", None] = None
    specification: SpecField | None = None
    _target: Union["DatValue", list["DatValue"], None] = field(init=False, default=None)

    @property
    def child(self) -> "DatValue | None":
        """Pointer target, or ``None`` if this value is not a pointer."""
        target = self._target
        return target if isinstance(target, DatValue) else None

    @child.setter
    def child(self, value: "DatValue | None") -> None:
        target = self._target
        if isinstance(target, list):
            raise TypeError("A list value cannot also be a pointer")
        self._target = value

    @property
    def children(self) -> list["DatValue"] | None:
        """List elements, or ``None`` if this value is not a list."""
        target = self._target
        return target if isinstance(target, list) else None

    @children.setter
    def children(self, value: list["DatValue"] | None) -> None:
        target = self._target
        if isinstance(target, DatValue):
            raise TypeError("A pointer value cannot also be a list")
        self._target = value

    def __repr__(self) -> str:
        return f"DatValue({self.get_value()!r})"

    def __lt__(self, other):
        return self.get_value() < _unwrap(other)

    def __le__(self, other):
        return self.get_value() <= _unwrap(other)

    def __eq__(self, other):
        return self.get_value() == _unwrap(other)

    def __gt__(self, other):
        return self.get_value() > _unwrap(other)

    def __ge__(self, other):
        return self.get_value() >= _unwrap(other)

    @property
    def data_size(self) -> int:
        """Byte length of the immediate target, excluding nested targets."""
        target = self._target
        if isinstance(target, list):
            if not target or not isinstance(self.value, tuple):
                return 0
            return (target[0].size or 0) * self.value[0]
        if target is None:
            raise TypeError("Only lists and pointers have data")
        if target.size is None:
            raise TypeError("Pointer value has no target size")
        return target.size

    @property
    def data_start_offset(self) -> int:
        if self.is_list and isinstance(self.value, tuple):
            return self.value[1]
        if self.is_pointer and isinstance(self.value, int):
            return self.value
        raise TypeError("Expected a list or pointer with a data offset")

    @property
    def data_end_offset(self) -> int:
        return self.data_start_offset + self.data_size

    @property
    def is_data(self) -> bool:
        return self.parent is not None

    @property
    def has_data(self) -> bool:
        return self._target is not None

    @property
    def is_list(self) -> bool:
        return isinstance(self._target, list)

    @property
    def is_pointer(self) -> bool:
        return isinstance(self._target, DatValue)

    @property
    def is_parsed(self) -> bool:
        return not isinstance(self.value, bytes)

    def get_value(self):
        """Recursively resolve pointers and lists, preserving empty lists."""
        if isinstance(self._target, DatValue):
            return self._target.get_value()
        if isinstance(self._target, list):
            return [child.get_value() for child in self._target]
        return self.value


def _unwrap(value):
    return value.get_value() if isinstance(value, DatValue) else value


class ColumnInfoAccessor(Protocol):
    """The part of a column layout a record reads."""

    def __getitem__(self, key: Literal["index"], /) -> ColumnIndex: ...


class DatRecordParent(Protocol):
    """The reader surface a :class:`DatRecord` depends on."""

    @property
    def file_name(self) -> str: ...

    @property
    def table_columns(self) -> Mapping[str, ColumnInfoAccessor]: ...

    @property
    def specification(self) -> TableSpec: ...


class DatRecord(list):
    """Table row with positional, named and virtual column lookups."""

    __slots__ = ("parent", "rowid")

    def __init__(self, parent: DatRecordParent, rowid: int) -> None:
        super().__init__()
        self.parent = parent
        self.rowid = RowId(rowid)

    def __getitem__(self, item):
        if not isinstance(item, str):
            return super().__getitem__(item)
        column = self.parent.table_columns.get(item)
        if column is not None:
            return _unwrap(list.__getitem__(self, column["index"]))

        field = self.parent.specification.virtual_fields.get(item)
        if field is None:
            raise KeyError(
                f"No column {item!r} in table {self.parent.file_name!r} row {self.rowid}"
            )
        values = [self[key] for key in field.fields]
        if field.zip:
            values = zip(*values, strict=False)
        if field.alias:
            return next((value for value in values if value is not None), None)
        return values

    def __repr__(self):
        return (
            "["
            + ", ".join(
                f"{{{key}: {value}}}" for key, value in zip(self.keys(), self, strict=False)
            )
            + "]"
        )

    def __hash__(self):
        return hash((self.parent.file_name, self.rowid))

    def __eq__(self, other):
        if isinstance(other, DatRecord):
            return self.parent.file_name == other.parent.file_name and self.rowid == other.rowid
        elif isinstance(other, IndexResult):
            return other.only() == self
        return False

    def iter(self):
        """Yield column name, dereferenced value and positional index."""
        for index, key in enumerate(self.keys()):
            yield key, self[key], index

    def keys(self):
        return self.parent.table_columns.keys()


class _DeferredDatRecord(DatRecord):
    """Resolve and memoize foreign keys and enums for cells a consumer reads."""

    __slots__ = ["_resolved"]

    def __init__(self, parent: "Table", rowid: int) -> None:
        super().__init__(parent, rowid)
        self._resolved = 0

    def _resolve(self, index: int) -> None:
        resolve = cast("Table", self.parent).deferred_relations.get(index)
        if resolve is not None and not (self._resolved & (1 << index)):
            self[index] = resolve(list.__getitem__(self, index))
            self._resolved |= 1 << index

    def __getitem__(self, item):
        if isinstance(item, str):
            column = self.parent.table_columns.get(item)
            if column is not None:
                self._resolve(column["index"])
        elif isinstance(item, slice):
            for index in range(*item.indices(len(self))):
                self._resolve(index)
        elif isinstance(item, int) and -len(self) <= item < len(self):
            self._resolve(item % len(self))
        return super().__getitem__(item)

    def __iter__(self):
        for index in range(len(self)):
            self._resolve(index)
            yield list.__getitem__(self, index)


class IndexResult(list[DatRecord]):
    """All rows matching an index key.

    Iteration and integer indexes operate on the list. Column names and row
    attributes require exactly one result, independent of schema uniqueness.
    """

    __slots__ = ["_reader", "_column"]

    def __init__(self, reader: "Table", column: ColumnName):
        super().__init__()
        self._reader = reader
        self._column = column

    def only(self) -> DatRecord:
        """Require one row when using an index result as a record."""
        if len(self) != 1:
            raise KeyError(
                f"Code accessing `{self._reader.file_name}.index['{self._column}']` assumed unique results, "
                f"but there were {len(self)} matches for the requested key. "
                f"Please update calling code to handle multiple results appropriately."
            )

        return self[0]

    def __eq__(self, other):
        if isinstance(other, DatRecord):
            return self.only() == other
        else:
            return super().__eq__(other)

    def __hash__(self):
        return hash(self.only())

    def __getitem__(self, item):
        if isinstance(item, str):
            return self.only()[item]
        return super().__getitem__(item)

    def __getattr__(self, name):
        if name in ("rowid", "parent", "iter", "keys"):
            return getattr(self.only(), name)
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")


CastResult: TypeAlias = DatValue | CellValue | list["CastResult"]
"""A raw value produced by a cast, before it is stored in a row."""


IndexKey: TypeAlias = CellValue | CellBytes | Enum | DatRecord
"""A value stored as a key in one column's lookup map."""

IndexMap: TypeAlias = defaultdict[IndexKey, IndexResult]
"""One column's lookup map from a cell value to its rows."""


class Table(ReprMixin):
    """Decode rows with a compiled binary layout and index them by column."""

    _table_offset = 4

    def __init__(
        self,
        file_name: str,
        *,
        use_dat_value: bool = True,
        specification: Specification | None,
        auto_build_index: bool = False,
        x64: bool = False,
        defer_relations: bool = False,
    ) -> None:
        self.auto_build_index = auto_build_index
        self._row_type = _DeferredDatRecord if defer_relations else DatRecord
        self.deferred_relations: dict[int, Callable[[object], object]] = {}
        self.x64 = x64
        self.index: dict[ColumnName, IndexMap] = {}
        self.data_parsed: list[DatValue] = []
        self.data_offset = 0
        self.file_length = 0
        self._file_raw = b""
        self.table_data: list[DatRecord] = []

        self.table_length = 0
        self.table_record_length = 0
        self.table_rows = 0

        file_name = file_name.replace(".datc64", ".dat64")
        self.file_name: TableName = TableName(file_name)

        self.use_dat_value = use_dat_value
        # Process specification
        if specification is None:
            raise SpecificationError(
                SpecificationError.ERRORS.RUNTIME_MISSING_SPECIFICATION,
                'No specification for "%s"' % file_name,
            )
        self.constants = specification.constants
        self.specification: TableSpec = specification[table_key(file_name)]

        self.table_columns: dict[ColumnName, ColumnInfo] = {}
        self.cast_spec: list[tuple[SpecField, Cast]] = []
        pointer = "Q" if x64 else "I"
        for index, (name, spec) in enumerate(self.specification.fields.items()):
            self.table_columns[name] = {"index": ColumnIndex(index), "section": spec}
            try:
                cell = _column_cast(spec.type, pointer)
            except ValueError as exc:
                raise ValueError(f"{self.file_name}.{name}: {exc}") from exc
            if not cell.layout.size:
                raise ValueError(f"{self.file_name}.{name}: string columns require a reference")
            self.cast_spec.append((spec, cell))

        # Unpack the whole fixed-width row at once. Each layout starts with '<'.
        self.cast_row = "<" + "".join(cell.layout.format[1:] for _, cell in self.cast_spec)
        self._row = struct.Struct(self.cast_row)
        self.cast_size = self._row.size
        self.columns = self.specification.columns
        self.columns_all = self.specification.columns_all
        self.columns_zip = self.specification.columns_zip
        self.columns_data = self.specification.columns_data
        self.columns_unique = self.specification.columns_unique

    def __iter__(self):
        return iter(self.table_data)

    def __getitem__(self, item):
        return self.table_data[item]

    def _index_columns(self, column: str | Iterable[str] | None) -> Iterable[str]:
        if column is None:
            return self.columns_unique
        if isinstance(column, str):
            return (column,)
        if not isinstance(column, Iterable):
            raise TypeError("column must be a string, an iterable of strings, or None")
        return column

    def build_index(self, column: str | Iterable[str] | None = None) -> None:
        """Rebuild the specified indexes or all unique indexes, including aliases."""
        aliases = {
            v.name: v.fields[0]
            for v in self.specification.virtual_fields.values()
            if v.alias and len(v.fields) == 1
        }
        columns = {aliases.get(name, name) for name in self._index_columns(column)}
        for name in columns:
            lookup: IndexMap = defaultdict(partial(IndexResult, self, name))
            if is_list_field_type(self.specification.fields[name].type):
                for row in self:
                    for key in row[name]:
                        lookup[key].append(row)
            else:
                for row in self:
                    lookup[row[name]].append(row)
            self.index[name] = lookup
        for alias, target in aliases.items():
            if target in columns:
                self.index[alias] = self.index[target]

    def ensure_index(self, column: str | Iterable[str] | None = None) -> None:
        """Build only missing indexes, preserving cached lookups."""
        missing = [name for name in self._index_columns(column) if name not in self.index]
        if missing:
            self.build_index(missing)

    def row_iter(self):
        return iter(self)

    def column_iter(self):
        for index in range(len(self.table_columns)):
            yield [row[index] for row in self]

    def _read_string(self, offset: int) -> tuple[str, int]:
        # A terminator can overlap the last UTF-16 code unit by one byte.
        end = self._file_raw.find(b"\0\0\0\0", offset)
        while end >= 0 and (end - offset) % 2:
            end = self._file_raw.find(b"\0\0\0\0", end + 1)
        if end < 0:
            raise ValueError(f"Unterminated string at offset {offset} in {self.file_name}")
        return self._file_raw[offset:end].decode("utf-16"), end - offset + 4

    def _cast_from_spec(
        self,
        spec: SpecField,
        cell: Cast,
        offset: int,
        parent: DatValue | None = None,
        data: tuple[int, ...] | None = None,
    ) -> CastResult:
        """Read one cell, retaining offsets and parent links only in DatValue mode."""
        if cell.kind is CastType.STRING:
            text, size = self._read_string(offset)
            return DatValue(text, offset, size, parent, spec) if self.use_dat_value else text

        if data is None:
            data = cell.layout.unpack_from(self._file_raw, offset)
        if cell.kind is CastType.VALUE:
            value = None if data[0] in _NULL_VALUES else data[0]
            return (
                DatValue(value, offset, cell.layout.size, parent, spec)
                if self.use_dat_value
                else value
            )

        target = cell.target
        if target is None:
            raise ValueError(f"Missing pointer target for {spec.name}")
        start = self.data_offset + data[-1]
        node = None
        if self.use_dat_value:
            pointer = data if cell.kind is CastType.LIST else data[0]
            node = DatValue(pointer, offset, cell.layout.size, parent, spec)

        # The same mode applies to every descendant of the pointer.
        if cell.kind is CastType.LIST:
            values = [
                self._cast_from_spec(spec, target, start + i * target.layout.size, node)
                for i in range(data[0])
            ]
            if node is None:
                return values
            node.children = cast(list[DatValue], values)
        else:
            child = self._cast_from_spec(spec, target, start, node)
            if node is None:
                return child
            node.child = cast(DatValue, child)
        self.data_parsed.append(node)
        return node

    def _process_row(self, rowid: int) -> DatRecord:
        offset = self._table_offset + rowid * self.table_record_length
        row = self._row_type(self, rowid)
        values = self._row.unpack_from(self._file_raw, offset)
        index = 0
        for spec, cell in self.cast_spec:
            end = index + (2 if cell.kind is CastType.LIST else 1)
            try:
                row.append(self._cast_from_spec(spec, cell, offset, data=values[index:end]))
            except Exception:
                warnings.warn(f"Failed to cast {spec.name} at offset {offset} in {self.file_name}")
                raise
            index = end
            offset += cell.layout.size
        return row

    def _data_start(self) -> DatSeparatorOffset:
        """Find the first separator aligned to a whole number of rows."""
        start = self._table_offset
        if not self.table_rows:
            if self._file_raw.startswith(DAT_FILE_MAGIC_NUMBER, start):
                return DatSeparatorOffset(start)
            raise ValueError(f'Did not find data magic number in empty table "{self.file_name}"')
        offset = self._file_raw.find(DAT_FILE_MAGIC_NUMBER, start)
        while offset >= 0:
            if (offset - start) % self.table_rows == 0:
                return DatSeparatorOffset(offset)
            offset = self._file_raw.find(DAT_FILE_MAGIC_NUMBER, offset + 1)
        raise ValueError(f'Did not find data magic number in "{self.file_name}"')

    def read(self, raw: bytes | BytesIO) -> list[DatRecord]:
        if isinstance(raw, BytesIO):
            raw = raw.read()
        if not isinstance(raw, bytes):
            raise TypeError(f"Expected bytes or BytesIO, got {type(raw).__name__}")
        self._file_raw = raw
        try:
            self.table_rows = struct.unpack_from("<I", raw)[0]
            self.file_length = len(raw)
            self.data_offset = self._data_start()
            self.table_length = self.data_offset - self._table_offset
            self.table_record_length = (
                self.table_length // self.table_rows if self.table_rows else 0
            )
            if self.table_rows and self.cast_size > self.table_record_length:
                raise SpecificationError(
                    SpecificationError.ERRORS.RUNTIME_ROWSIZE_MISMATCH,
                    f'"{self.file_name}": Specification row size {self.cast_size} vs real size {self.table_record_length}',
                )
            self.index.clear()
            self.data_parsed.clear()
            self.table_data = [self._process_row(i) for i in range(self.table_rows)]
        finally:
            # Rows own their values. Release the raw bundle even on a failed read.
            self._file_raw = b""
        if self.auto_build_index:
            self.build_index()
        return self.table_data


class DatFile(AbstractFileReadOnly[Table]):
    """
    Representation of a .dat file.

    Attributes
    ----------
    reader : Table
        reference to the Table instance once :meth:`read` has been called
    """

    reader: Table | None

    def __init__(self, file_name: str, specification: Specification | None) -> None:
        """
        Parameters
        ----------
        file_name : str
            Name of the .dat file
        """
        self._file_name = file_name
        self.reader = None
        self.specification = specification

    def __repr__(self):
        return 'DatFile<%s>(file_name="%s")' % (hex(id(self)), self._file_name)

    def _read(
        self,
        buffer: ReadBuffer,
        *args: object,
        use_dat_value: bool = True,
        auto_build_index: bool = False,
        x64: bool = False,
        defer_relations: bool = False,
    ) -> Table:
        reader = Table(
            self._file_name,
            specification=self.specification,
            use_dat_value=use_dat_value,
            auto_build_index=auto_build_index,
            x64=x64,
            defer_relations=defer_relations,
        )
        self.reader = reader
        reader.read(buffer.read())
        return reader


@doc(
    doc=AbstractFileCache,
    prepend="""
    Read dat files in a relational matter and cache them for further use.

    The relational reader will process **all** relations upon accessing a dat
    file; this means any field marked as relation or enum in the specification
    will be processed and the pointer will be replaced with the actual value.


    For example, if a row "OtherKey" points to another file "OtherDatFil.dat",
    the contents of "OtherKey" will no longer be a reference like 0, but instead
    the actual row from the file "OtherDatFile.dat".

    As a result you have equivalence of:

    * rr["DatFile.dat"]["OtherKey"]["OtherDatFileValue"]
    * rr["OtherDatFile.dat"][0]["OtherDatFileValue"]


    Enums are processed in a similar fashion, except they'll be replaced with
    the according enum instance from :py:mod:`PyPoE.game.constants` for the
    specific value.
""",
)
class RelationalReader(AbstractFileCache[DatFile, Table]):
    FILE_TYPE = DatFile

    @doc(
        doc=AbstractFileCache.__init__,
        append="""
    Parameters
    ----------
    raise_error_on_missing_relation : bool
        Raises error instead of issuing an warning when a relation is broken
    language : str
        language subdirectory in data directory
    relation_columns : RelationColumns or None
        Optional projection of foreign-key columns to resolve, keyed by
        logical table name (e.g. "BaseItemTypes.dat"). Unlisted foreign keys
        stay raw. ``None`` resolves every relation.
    defer_relations : bool
        Resolve foreign keys and enums only when a cell is read. Useful for
        consumers that render a few rows rather than traversing the table graph.
    """,
    )
    def __init__(
        self,
        raise_error_on_missing_relation=False,
        specification: Specification = stable.specification,
        language: Language | None = None,
        *args,
        relation_columns: RelationColumns | None = None,
        defer_relations: bool = False,
        **kwargs,
    ):
        self.raise_error_on_missing_relation = raise_error_on_missing_relation
        self._relation_columns: RelationColumns | None = relation_columns
        self._defer_relations = defer_relations
        self._relation_tables: dict[TableName, Table | None] = {}
        self.specification = specification
        self._language: Language | None = language
        super().__init__(*args, instance_options={"specification": specification}, **kwargs)

    def __getitem__(self, item: str) -> Table:
        """Resolve a logical table name (or an exact client path) and read it."""
        prefer_x64 = self.read_options.get("x64")
        _, table = find_table(
            item,
            self.get_file,
            sequel=self.specification.sequel,
            language=self._language,
            prefer_x64=prefer_x64 if isinstance(prefer_x64, bool) else None,
        )
        if table.reader is None:
            raise RuntimeError(f"Table {item!r} has no parsed reader")
        return table.reader

    def _get_read_args(self, file_name: str) -> dict[str, object]:
        options = super()._get_read_args(file_name)
        options["x64"] = table_is_64bit(file_name)
        options["defer_relations"] = self._defer_relations
        return options

    def _set_value(self, obj, other, relation: RelationTarget | None):
        if obj is None:
            obj = None
        elif relation is not None and relation.column:
            try:
                obj = other.index[relation.column][obj]
                if not obj:
                    raise KeyError(obj)
            except KeyError as exc:
                msg = 'Did not find proper value for foreign key "%s" with value "%s" in %s' % (
                    relation.column,
                    obj,
                    other.file_name,
                )
                if self.raise_error_on_missing_relation:
                    raise SpecificationError(
                        SpecificationError.ERRORS.RUNTIME_MISSING_FOREIGN_KEY, msg
                    ) from exc
                else:
                    warnings.warn(msg, SpecificationWarning)
                    obj = None
        else:
            # offset is default 0
            target_offset = relation.offset if relation is not None else 0
            try:
                obj = other[obj - target_offset]
            except IndexError as exc:
                msg = "Did not find proper value at index %s in %s" % (
                    obj - target_offset,
                    other.file_name,
                )
                if self.raise_error_on_missing_relation:
                    raise SpecificationError(
                        SpecificationError.ERRORS.RUNTIME_MISSING_FOREIGN_KEY, msg
                    ) from exc
                else:
                    warnings.warn(msg, SpecificationWarning)
                    obj = None
            except ValueError as exc:
                # probably need to add a value to the enum in <game>constants.py
                msg = "Did not find proper value for %s in %s" % (
                    obj - target_offset,
                    other,
                )
                if self.raise_error_on_missing_relation:
                    raise SpecificationError(
                        SpecificationError.ERRORS.RUNTIME_MISSING_FOREIGN_KEY, msg
                    ) from exc
                else:
                    warnings.warn(msg, SpecificationWarning)
                    obj = None
        return obj

    def _dv_set_value(self, value, other, relation: RelationTarget | None):
        if value.is_pointer:
            self._dv_set_value(value.child, other, relation)
        elif value.is_list:
            [self._dv_set_value(dv, other, relation) for dv in value.children]
        else:
            value.value = self._set_value(value.value, other, relation)

        return value

    def _simple_set_value(self, value, other, relation: RelationTarget | None):
        if isinstance(value, list):
            return [self._set_value(item, other, relation) for item in value]
        else:
            return self._set_value(value, other, relation)

    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        opts = super()._get_file_instance_args(file_name)
        opts["file_name"] = file_name.split("/")[-1]
        return opts

    def _relation_table(self, file_name, source_column, relation):
        try:
            return self[relation.table]
        except FileNotFoundError as exc:
            msg = f'Did not find table {relation.table} for foreign ref column "{source_column}" in {file_name}'
            if self.raise_error_on_missing_relation:
                raise SpecificationError(
                    SpecificationError.ERRORS.RUNTIME_MISSING_FOREIGN_KEY, msg
                ) from exc
            warnings.warn(msg, SpecificationWarning)
            return None

    def _deferred_value(self, file_name, source_column, relation, value):
        raw = value.get_value() if isinstance(value, DatValue) else value
        if raw is None or (isinstance(raw, list) and not raw):
            return value  # An empty reference needs no target table.
        table = relation.table
        if table not in self._relation_tables:
            self._relation_tables[table] = self._relation_table(file_name, source_column, relation)
        other = self._relation_tables[table]
        if other is None:
            return value
        if relation.column:
            other.ensure_index(relation.column)
        convert = self._dv_set_value if isinstance(value, DatValue) else self._simple_set_value
        return convert(value, other, relation)

    def _after_load(self, file_name: str, file: DatFile) -> None:
        """Resolve every relation in a newly cached dat file.

        The base cache stores the file before calling this hook, so a relation
        that points back to this table sees the cached instance.
        """
        reader = file.reader
        if reader is None:
            raise SpecificationError(
                SpecificationError.ERRORS.RUNTIME_MISSING_SPECIFICATION,
                f'No reader for "{file_name}"',
            )
        vf = self._dv_set_value if reader.use_dat_value else self._simple_set_value

        relation_columns = self._relation_columns
        included = (
            None if relation_columns is None else relation_columns.get(table_key(file_name), ())
        )
        for source_column, field_spec in reader.specification.fields.items():
            if field_spec.key:
                if included is not None and source_column not in included:
                    continue
                relation = RelationTarget(
                    TableName(field_spec.key), field_spec.key_id, field_spec.key_offset
                )
                index = reader.table_columns[source_column]["index"]
                if self._defer_relations:
                    # DatFile.read has already built schema indexes on raw keys,
                    # including indexes callers intentionally query by row ID.
                    reader.deferred_relations[index] = partial(
                        self._deferred_value, file_name, source_column, relation
                    )
                    continue

                df_other_reader = self._relation_table(file_name, source_column, relation)
                if df_other_reader is None:
                    continue

                # Don't need to rebuild the index if it was specified as generic
                # read option already.
                if (
                    not self.read_options.get("auto_build_index")
                    and not relation.offset
                    and relation.column
                ):
                    df_other_reader.build_index(relation.column)

                for i, row in enumerate(reader.table_data):
                    try:
                        reader.table_data[i][index] = vf(
                            list.__getitem__(row, index),
                            df_other_reader,
                            relation,
                        )
                    except SpecificationError as e:
                        raise SpecificationError(
                            e.code,
                            "%(fn)s row %(row)s column %(cn)s -> %(on)s: %(msg)s"
                            % {
                                "fn": file_name,
                                "row": i,
                                "cn": source_column,
                                "on": relation.table,
                                "msg": e.msg,
                            },
                        ) from e
            elif field_spec.enum:
                const_enum = getattr(self.specification.constants, field_spec.enum)
                index = reader.table_columns[source_column]["index"]
                if self._defer_relations:
                    reader.deferred_relations[index] = partial(vf, other=const_enum, relation=None)
                    continue

                for i, row in enumerate(reader.table_data):
                    reader.table_data[i][index] = vf(
                        value=list.__getitem__(row, index),
                        other=const_enum,
                        relation=None,
                    )
