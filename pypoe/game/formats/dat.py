"""Read fixed-width DAT rows and resolve pointers, enums and cross-table keys.

Use DatFile for a single table. RelationalReader manages references among
tables and can defer lookups until a record is accessed.
"""

import operator
import struct
import warnings
from collections import UserDict, defaultdict
from collections.abc import (
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
    Sequence,
)
from dataclasses import dataclass, field
from enum import Enum, auto
from functools import cached_property, lru_cache, partial
from io import BytesIO
from itertools import starmap
from types import MappingProxyType
from typing import (
    TYPE_CHECKING,
    Literal,
    NamedTuple,
    Protocol,
    SupportsIndex,
    TypedDict,
    TypeGuard,
    cast,
    final,
    overload,
    override,
)
from weakref import WeakKeyDictionary

from pypoe.game.formats.identity import Language, RowId, TableName
from pypoe.game.formats.table_paths import find_table, table_is_64bit, table_key
from pypoe.game.schemas import load
from pypoe.game.schemas.errors import SpecificationError, SpecificationWarning
from pypoe.game.schemas.fields import Field as SpecField
from pypoe.game.schemas.fields import (
    FieldName,
    Specification,
    TableSpec,
    VirtualField,
    is_list_field_type,
)
from pypoe.game.storage.cache import AbstractFileCache
from pypoe.game.storage.common import AbstractFileReadOnly, ReadBuffer
from pypoe.support.enums import NumericEnumMeta
from pypoe.support.mixins import ReprMixin
from pypoe.support.options import validate_options

if TYPE_CHECKING:
    from pypoe.game.storage.filesystem import FileSystem

__all__ = [
    "DAT_FILE_MAGIC_NUMBER",
    "DatFile",
    "DatRecord",
    "IndexResult",
    "RelationalReader",
]

DAT_FILE_MAGIC_NUMBER = b"\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb"

type ColumnName = FieldName
type RelationColumns = Mapping[str, Collection[ColumnName]]
type CellValue = int | float | str | bool | None
type ResolvedValue = DatCell
type DatCell = (
    CellValue
    | bytes
    | tuple[int, ...]
    | list[DatCell]
    | DatRecord
    | IndexResult
    | Enum
    | DatValue
    | Iterator[tuple[DatCell, ...]]
)


class CastType(Enum):
    VALUE = auto()
    STRING = auto()
    LIST = auto()
    POINTER = auto()


class Cast(NamedTuple):
    """Fixed-width layout and, for pointers, the layout at the destination."""

    kind: CastType
    layout: struct.Struct
    target: Cast | None = None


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
_NULL_CODES = "iIqQ"
_NULL_VALUES = frozenset(
    {-0x1010102, 0xFEFEFEFE, -0x101010101010102, 0xFEFEFEFEFEFEFEFE, 0xFFFFFFFF}
)


@lru_cache(maxsize=256)
def _column_cast(kind: str, pointer: str) -> Cast:
    """Compile the field once. Foreign row IDs have a second, unused word.

    Returns:
        The compiled cast for the field type.

    Raises:
        ValueError: The field type is unknown or unsupported.
    """
    if kind in _SCALARS:
        return Cast(CastType.VALUE, struct.Struct("<" + _SCALARS[kind]))
    if kind == "string":
        return Cast(CastType.STRING, struct.Struct("<"))
    if kind in {"ref|generic", "ref|self"}:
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


class _ColumnCast(NamedTuple):
    """Where to find a column in the binary row and its unpacked tuple."""

    column: int
    field: SpecField
    cast: Cast
    offset: int
    values: slice[int, int, None]


class _RowPlan(NamedTuple):
    """One immutable layout shared by eager, wrapped and deferred readers."""

    row: struct.Struct
    columns: tuple[_ColumnCast, ...]
    pointers: tuple[_ColumnCast, ...]
    nullable: tuple[int, ...]
    positions: MappingProxyType[str, int]
    aliases: Mapping[str, str]


# Keep both pointer widths for as long as their schema is in use. Weak keys let
# a schema's compiled plans be collected together with the schema.
_PLANS: WeakKeyDictionary[TableSpec, dict[bool, _RowPlan]] = WeakKeyDictionary()


def _row_plan(table: TableSpec, file_name: str, *, x64: bool) -> _RowPlan:
    plans = _PLANS.setdefault(table, {})
    if x64 in plans:
        return plans[x64]
    columns: list[_ColumnCast] = []
    formats: list[str] = []
    nullable: list[int] = []
    offset = position = 0
    for index, (name, spec) in enumerate(table.fields.items()):
        try:
            cell = _column_cast(spec.type, "Q" if x64 else "I")
        except ValueError as exc:
            raise ValueError(f"{file_name}.{name}: {exc}") from exc
        if not cell.layout.size:
            raise ValueError(f"{file_name}.{name}: string columns require a reference")
        fmt = cell.layout.format[1:]
        formats.append(fmt)
        # Only 32/64-bit integers can encode the reserved integer markers.
        if cell.kind is CastType.VALUE and fmt[0] in _NULL_CODES:
            nullable.append(position)
        end = position + (2 if cell.kind is CastType.LIST else 1)
        columns.append(_ColumnCast(index, spec, cell, offset, slice(position, end)))
        position = end
        offset += cell.layout.size

    plans[x64] = _RowPlan(
        struct.Struct("<" + "".join(formats)),
        tuple(columns),
        tuple(slot for slot in columns if slot.cast.kind is not CastType.VALUE),
        tuple(nullable),
        MappingProxyType({name: i for i, name in enumerate(table.fields)}),
        MappingProxyType(table.aliases(file_name)),
    )
    return plans[x64]


@final
@dataclass(slots=True, eq=False, repr=False)
class DatValue:
    """A stored value and its location. Comparisons use the dereferenced value.

    A pointer holds a byte offset. A list holds a count and an offset. In both
    cases the target lives in the variable data section and can itself contain
    pointers. Retain the target tree only for readers requesting this metadata.
    """

    value: DatCell = None
    offset: int | None = None
    size: int | None = None
    parent: DatValue | Table | None = None
    specification: SpecField | None = None
    target: DatValue | list[DatValue] | None = field(init=False, default=None)

    @property
    def child(self) -> DatValue | None:
        return self.target if isinstance(self.target, DatValue) else None

    @property
    def children(self) -> list[DatValue] | None:
        return self.target if isinstance(self.target, list) else None

    @override
    def __repr__(self) -> str:
        return f"DatValue({self.get_value()!r})"

    def __lt__(self, other: object) -> bool:
        return _compare(self.get_value(), _unwrap(other), "lt")

    def __le__(self, other: object) -> bool:
        return _compare(self.get_value(), _unwrap(other), "le")

    @override
    def __eq__(self, other: object) -> bool:
        return bool(self.get_value() == _unwrap(other))

    @override
    def __hash__(self) -> int:
        raise TypeError("unhashable type")

    def __gt__(self, other: object) -> bool:
        return _compare(self.get_value(), _unwrap(other), "gt")

    def __ge__(self, other: object) -> bool:
        return _compare(self.get_value(), _unwrap(other), "ge")

    @property
    def data_size(self) -> int:
        """Byte length of the immediate target, excluding nested targets.

        Returns:
            The immediate target byte length.

        Raises:
            TypeError: The value has no target size.
        """
        target = self.target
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
    def is_list(self) -> bool:
        return isinstance(self.target, list)

    @property
    def is_pointer(self) -> bool:
        return isinstance(self.target, DatValue)

    @property
    def is_parsed(self) -> bool:
        return not isinstance(self.value, bytes)

    def get_value(self) -> ResolvedValue:
        """Recursively resolve pointers and lists, preserving empty lists.

        Returns:
            The resolved cell value.
        """
        if isinstance(self.target, DatValue):
            return self.target.get_value()
        if isinstance(self.target, list):
            return [child.get_value() for child in self.target]
        return self.value


def _unwrap(value: object) -> object:
    return value.get_value() if isinstance(value, DatValue) else value


def _is_sequence(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, (list, tuple))


def _index_key(value: object) -> IndexKey:
    if (
        isinstance(value, (int, float, str, bool, bytes, Enum, DatRecord, IndexResult))
        or value is None
    ):
        return value
    raise TypeError(f"Unsupported index key type: {type(value).__name__}")


def _compare_ordered[ComparableT: (int, float, str, bytes)](
    left: ComparableT, right: ComparableT, operation: Literal["lt", "le", "gt", "ge"]
) -> bool:
    if operation == "lt":
        return left < right
    if operation == "le":
        return left <= right
    if operation == "gt":
        return left > right
    return left >= right


def _compare_pair(
    left: object, right: object, operation: Literal["lt", "le", "gt", "ge"]
) -> bool | None:
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return _compare_ordered(left, right, operation)
    if isinstance(left, str) and isinstance(right, str):
        return _compare_ordered(left, right, operation)
    if isinstance(left, bytes) and isinstance(right, bytes):
        return _compare_ordered(left, right, operation)
    return None


def _compare_sequences(
    left: Sequence[object], right: Sequence[object], operation: Literal["lt", "le", "gt", "ge"]
) -> bool:
    for left_item, right_item in zip(left, right, strict=False):
        if left_item == right_item:
            continue
        return _compare(
            _unwrap(left_item), _unwrap(right_item), "lt" if operation in {"lt", "le"} else "gt"
        )
    if len(left) == len(right):
        return operation in {"le", "ge"}
    return len(left) < len(right) if operation in {"lt", "le"} else len(left) > len(right)


def _compare(left: object, right: object, operation: Literal["lt", "le", "gt", "ge"]) -> bool:
    result = _compare_pair(left, right, operation)
    if result is not None:
        return result
    if _is_sequence(left) and _is_sequence(right):
        return _compare_sequences(left, right, operation)
    raise TypeError(f"Cannot compare {type(left).__name__} and {type(right).__name__}")


class EnumLookup(Protocol):
    def __getitem__(self, name: int | str) -> Enum: ...


class DatRecordParent(Protocol):
    """The reader surface a DatRecord depends on."""

    @property
    def file_name(self) -> str: ...

    @property
    def table_columns(self) -> Mapping[str, int]: ...

    @property
    def specification(self) -> TableSpec: ...


class DatRecord(Sequence[DatCell]):
    """A row has stable identity, even when its cells are lazy or edited."""

    __slots__: tuple[str, ...] = ("_cells", "parent", "rowid")
    _cells: list[DatCell]
    parent: DatRecordParent
    rowid: RowId

    def __init__(
        self, parent: DatRecordParent, rowid: int, cells: list[DatCell] | None = None
    ) -> None:
        self.parent = parent
        self.rowid = RowId(rowid)
        self._cells = [] if cells is None else cells

    @override
    def __len__(self) -> int:
        return len(self._cells)

    @override
    def __iter__(self) -> Iterator[DatCell]:
        return iter(self._cells)

    def copy(self) -> list[DatCell]:
        return list(self)

    def extend(self, values: Iterable[DatCell]) -> None:
        self._cells.extend(values)

    def append(self, value: DatCell) -> None:
        self._cells.append(value)

    def __setitem__(self, index: SupportsIndex, value: DatCell) -> None:
        self._cells[index] = value

    def _cell(self, position: int) -> DatCell:
        return self._cells[position]

    @overload
    def __getitem__(self, item: SupportsIndex) -> DatCell: ...

    @overload
    def __getitem__(self, item: slice) -> list[DatCell]: ...

    @overload
    def __getitem__(self, item: str) -> DatCell: ...

    @override
    def __getitem__(self, item: SupportsIndex | slice | str) -> DatCell:
        if isinstance(item, str):
            column = self.parent.table_columns.get(item)
            if column is None:
                return self._virtual(item)
            value = self._cell(column)
            return value.get_value() if isinstance(value, DatValue) else value
        if isinstance(item, slice):
            return [self._cell(i) for i in range(*item.indices(len(self)))]
        position = operator.index(item)
        return self._cell(position if position >= 0 else range(len(self))[position])

    def get(self, key: str, default: DatCell = None) -> DatCell:
        """Use a default for absent schema fields only. Link errors still propagate.

        Returns:
            The field value or the supplied default.
        """
        if key in self.parent.table_columns or key in self.parent.specification.virtual_fields:
            return self[key]
        return default

    def _virtual(self, item: str) -> DatCell:
        field = self.parent.specification.virtual_fields.get(item)
        if field is None:
            msg = f"No column {item!r} in table {self.parent.file_name!r} row {self.rowid}"
            raise KeyError(msg)
        if target := field.target:
            return self[target]
        if field.alias:
            return next((value for key in field.fields if (value := self[key]) is not None), None)
        if field.zip:
            return self._zip_columns(item, field)
        return [self[key] for key in field.fields]

    def _zip_columns(self, item: str, field: VirtualField) -> Iterator[tuple[DatCell, ...]]:
        # Check all lengths before yielding. Fixed-width scalar groups may
        # have trailing slots, but every variable-length list must agree.
        columns: list[list[DatCell]] = []
        lengths: set[int] = set()
        for key in field.fields:
            column = self[key]
            if not isinstance(column, list):
                raise TypeError(f"{item}: expected a list or scalar group in {key}")
            columns.append(column)
            if not self.parent.specification.is_scalar_group(key):
                lengths.add(len(column))
        lengths = lengths or set(map(len, columns))
        size = min(lengths, default=0)
        if len(lengths) > 1 or any(len(col) < size for col in columns):
            sizes = ", ".join(
                f"{key}={len(v)}" for key, v in zip(field.fields, columns, strict=True)
            )
            raise ValueError(
                f"{self.parent.file_name} row {self.rowid}: {item} has unequal lengths: {sizes}"
            )
        return zip(*(col if len(col) == size else col[:size] for col in columns), strict=True)

    def _read_cell(self, table: Table, column: int) -> CastResult:
        if not table.owns_row(self):
            raise ValueError(f"{table.file_name}: row no longer belongs to this table")
        return table.raw_cell(self.rowid, column)

    def raw(self, key: str) -> object:
        """Read a physical field without following links. Binary sources require deferred cells.

        Returns:
            The unresolved field value.
        """
        if isinstance(self.parent, Table) and self.parent.file_length:
            key = self.parent.resolve_alias(key)
            return _unwrap(self._read_cell(self.parent, self.parent.table_columns[key]))
        # Hand-built rows have no backing bytes.
        return self[key]

    @override
    def __repr__(self) -> str:
        fields = (f"{{{key}: {value}}}" for key, value in zip(self.keys(), self, strict=False))
        return "[" + ", ".join(fields) + "]"

    @override
    def __hash__(self) -> int:
        return hash((self.parent.file_name, self.rowid))

    @override
    def __eq__(self, other: object) -> bool:
        if isinstance(other, IndexResult):
            other = other.only()
        return (
            isinstance(other, DatRecord)
            and self.rowid == other.rowid
            and self.parent.file_name == other.parent.file_name
        )

    def iter(self) -> Iterable[tuple[str, DatCell, int]]:
        """Yield column name, dereferenced value and positional index.

        Yields:
            Each column name, value, and row position.
        """
        for index, key in enumerate(self.keys()):
            yield key, self[key], index

    def keys(self) -> Iterable[str]:
        return self.parent.table_columns.keys()


class _Unread(Enum):
    UNREAD = auto()


_UNREAD = _Unread.UNREAD


class _DeferredDatRecord(DatRecord):
    """Decode and resolve only the cells an exporter needs."""

    __slots__: tuple[str, ...] = ("_resolved",)
    _resolved: int

    def __init__(self, parent: Table, rowid: int, cells: list[DatCell] | None = None) -> None:
        super().__init__(parent, rowid, parent.blank_row.copy() if cells is None else cells)
        self._resolved = 0

    @override
    def _cell(self, position: int) -> DatCell:
        parent = self.parent
        if not isinstance(parent, Table):
            raise TypeError("Deferred row requires a Table parent")
        value = self._cells[position]
        if value is _UNREAD:
            value = self._read_cell(parent, position)
            self._cells[position] = value
        # Unique indexes can cache raw keys before resolvers are registered.
        resolve = parent.deferred_relations.get(position)
        if resolve is not None and value is not None and not self._resolved & (1 << position):
            value = resolve(value)
            self._cells[position] = value
            self._resolved |= 1 << position
        return value

    @override
    def __iter__(self) -> Iterator[DatCell]:
        return (self._cell(i) for i in range(len(self)))


type _Match = int | DatRecord


@final
class IndexResult(Sequence[DatRecord]):
    """Matches in table order. Field access requires exactly one match."""

    __slots__ = ("_column", "_generation", "_matches", "_reader")

    def __init__(self, reader: Table, column: ColumnName) -> None:
        self._reader = reader
        self._column = column
        self._generation = reader.generation
        self._matches: _Match | list[_Match] | None = None

    def append(self, row: _Match) -> None:
        """Keep the first match inline. Only duplicate keys need a list."""
        if self._matches is None:
            self._matches = row
        elif isinstance(self._matches, list):
            self._matches.append(row)
        else:
            self._matches = [self._matches, row]

    def add_position(self, row: int) -> None:
        self.append(row)

    @property
    def _entries(self) -> Sequence[_Match]:
        matches = self._matches
        if matches is None:
            return ()
        return matches if isinstance(matches, list) else (matches,)

    def _record(self, match: _Match) -> DatRecord:
        if self._generation != self._reader.generation:
            raise ValueError(f"{self._reader.file_name}: index no longer belongs to this table")
        return self._reader[match] if isinstance(match, int) else match

    @override
    def __len__(self) -> int:
        return len(self._entries)

    @override
    def __iter__(self) -> Iterator[DatRecord]:
        return map(self._record, self._entries)

    @override
    def __repr__(self) -> str:
        return repr(list(self))

    def only(self) -> DatRecord:
        """Require one row when using an index result as a record.

        Returns:
            The sole matching row.

        Raises:
            KeyError: The result does not contain exactly one row.
        """
        if self._matches is None or isinstance(self._matches, list):
            raise KeyError(
                f"{self._reader.file_name}.index[{self._column!r}] assumed unique results, but there were {len(self)} matches for the requested key."
            )
        self._matches = self._record(self._matches)
        return self._matches

    @override
    def __hash__(self) -> int:
        return hash(self.only())

    @override
    def __eq__(self, other: object) -> bool:
        if isinstance(other, DatRecord):
            return self.only() == other
        return list(self) == (list(other) if isinstance(other, IndexResult) else other)

    @overload
    def __getitem__(self, item: SupportsIndex) -> DatRecord: ...

    @overload
    def __getitem__(self, item: slice) -> list[DatRecord]: ...

    @overload
    def __getitem__(self, item: str) -> DatCell: ...

    @override
    def __getitem__(
        self, item: SupportsIndex | slice | str
    ) -> DatRecord | list[DatRecord] | DatCell:
        if isinstance(item, str):
            return self.only()[item]
        if isinstance(item, slice):
            return [self._record(match) for match in self._entries[item]]
        return self._record(self._entries[operator.index(item)])

    @property
    def rowid(self) -> RowId:
        return self.only().rowid

    @property
    def parent(self) -> DatRecordParent:
        return self.only().parent

    def keys(self) -> Iterable[str]:
        return self.only().keys()

    def iter(self) -> Iterable[tuple[str, DatCell, int]]:
        return self.only().iter()

    def raw(self, key: str) -> object:
        return self.only().raw(key)

    def get(self, key: str, default: DatCell = None) -> DatCell:
        return self.only().get(key, default)


type CastResult = DatCell
"""A raw value produced by a cast, before it is stored in a row."""


type IndexKey = CellValue | bytes | Enum | DatRecord | IndexResult
"""A value stored as a key in one column's lookup map."""

type _Index = defaultdict[IndexKey, IndexResult]
type IndexMap = Mapping[IndexKey, IndexResult]
"""One column's lookup map from a cell value to its rows."""


class _LazyIndexes(UserDict[ColumnName, IndexMap]):
    """Keep direct index[column] lookups working without scanning unrelated columns."""

    table: Table

    def __init__(self, table: Table) -> None:
        super().__init__()
        self.table = table

    def __missing__(self, name: str) -> IndexMap:
        if self.table.resolve_alias(name) not in self.table.specification.columns_unique:
            raise KeyError(name)
        self.table.build_index(name)
        return self[name]


def _dat_value(value: CastResult) -> DatValue:
    if isinstance(value, DatValue):
        return value
    raise TypeError(f"Expected a DatValue node, got {type(value).__name__}")


def _unpack_values(layout: struct.Struct, buffer: bytes, offset: int) -> tuple[int | float, ...]:
    values: tuple[int | float, ...] = layout.unpack_from(buffer, offset)
    return values


def _scalar(value: float) -> int | float | None:
    # Floats can numerically equal an integer sentinel without encoding a null.
    return None if value in _NULL_VALUES and type(value) is int else value


def _int_value(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"Expected integer layout value, got {type(value).__name__}")
    return value


class _TableOptions(TypedDict, total=False):
    use_dat_value: bool
    auto_build_index: bool | Literal["lazy"]
    x64: bool
    defer_relations: bool
    defer_cells: bool
    allow_trailing_columns: bool


@dataclass(frozen=True, slots=True)
class _TableConfig:
    use_dat_value: bool = True
    auto_build_index: bool | Literal["lazy"] = False
    x64: bool = False
    defer_relations: bool = False
    defer_cells: bool = False
    allow_trailing_columns: bool = False

    @classmethod
    def from_options(cls, options: Mapping[str, object]) -> _TableConfig:
        validate_options("Table.__init__", options, _TableOptions)
        values = dict(options)
        return cls(
            use_dat_value=cast("bool", values.get("use_dat_value", True)),
            auto_build_index=cast("bool | Literal['lazy']", values.get("auto_build_index", False)),
            x64=cast("bool", values.get("x64", False)),
            defer_relations=cast("bool", values.get("defer_relations", False)),
            defer_cells=cast("bool", values.get("defer_cells", False)),
            allow_trailing_columns=cast("bool", values.get("allow_trailing_columns", False)),
        )


@final
class Table(ReprMixin):
    """Decode rows with a compiled binary layout and index them by column."""

    _table_offset = 4
    generation: int = 0

    def __init__(
        self,
        file_name: str,
        *,
        specification: Specification | None,
        **options: object,
    ) -> None:
        config = _TableConfig.from_options(options)
        self._allow_trailing_columns = config.allow_trailing_columns
        self.auto_build_index = config.auto_build_index
        self._row_type = _DeferredDatRecord if config.defer_relations else DatRecord
        self._defer_cells = config.defer_cells
        self.x64 = config.x64
        if config.auto_build_index == "lazy" and not config.defer_cells:
            raise ValueError("Lazy indexes require deferred cells")
        self.index: MutableMapping[ColumnName, IndexMap] = (
            _LazyIndexes(self) if config.auto_build_index == "lazy" else {}
        )
        self.data_offset = 0
        self.file_length = 0
        self._file_raw = b""
        self._rows: list[DatRecord | None] | None = []

        self.table_length = 0
        self.table_record_length = 0
        self.table_rows = 0

        file_name = file_name.replace(".datc64", ".dat64")
        self.file_name: TableName = TableName(file_name)

        self.use_dat_value = config.use_dat_value
        # Process specification
        if specification is None:
            raise SpecificationError(
                SpecificationError.ERRORS.RUNTIME_MISSING_SPECIFICATION,
                f'No specification for "{file_name}"',
            )
        self.specification: TableSpec = specification[table_key(file_name)]

        plan = self._plan = _row_plan(self.specification, file_name, x64=config.x64)
        self.table_columns = plan.positions.copy()
        self.deferred_relations: dict[int, Callable[[DatCell], DatCell]] = {}
        self.cast_size = plan.row.size
        self._blank_row: list[DatCell] = [_UNREAD] * len(plan.columns) if config.defer_cells else []
        self._aliases = plan.aliases

    def column_cast(self, name: str) -> Cast:
        """Return the physical decoder, including the selected pointer width.

        Returns:
            The compiled cast for the column.
        """
        return self._plan.columns[self.table_columns[name]].cast

    def column_plan(self, name: str) -> _ColumnCast:
        """Return the compiled column plan for a physical field.

        Returns:
            The compiled column plan.
        """
        return self._plan.columns[self.table_columns[name]]

    def resolve_alias(self, name: str) -> str:
        """Map a schema alias to its physical column name.

        Returns:
            The physical column name.
        """
        return self._aliases.get(name, name)

    def owns_row(self, row: DatRecord) -> bool:
        """Check that a row still occupies its original slot in this table.

        Returns:
            True when the row belongs to this table.
        """
        rows = self._rows
        return rows is not None and row.rowid < len(rows) and rows[row.rowid] is row

    @property
    def defer_cells(self) -> bool:
        return self._defer_cells

    @property
    def blank_row(self) -> list[DatCell]:
        return self._blank_row

    @cached_property
    def table_data(self) -> list[DatRecord]:
        """Materialize every row only when a caller needs the mutable row list."""
        if self._rows is None:
            self._rows = [_DeferredDatRecord(self, i) for i in range(self.table_rows)]
        elif self._defer_cells:
            for i, row in enumerate(self._rows):
                if row is None:
                    self._rows[i] = _DeferredDatRecord(self, i)
        return cast("list[DatRecord]", self._rows)

    def _scan_row(self, i: int, generation: int) -> DatRecord | None:
        if self.generation != generation:
            raise ValueError(f"{self.file_name}: table changed during scan")
        return rows[i] if (rows := self._rows) is not None else None

    def __iter__(self) -> Iterator[DatRecord]:
        generation = self.generation
        for i in range(self.table_rows if self._rows is None else len(self._rows)):
            row = self._scan_row(i, generation)
            yield self[i] if row is None else row

    @overload
    def __getitem__(self, item: int) -> DatRecord: ...

    @overload
    def __getitem__(self, item: slice) -> list[DatRecord]: ...

    def __getitem__(self, item: int | slice) -> DatRecord | list[DatRecord]:
        rows = self._rows
        if isinstance(item, slice):
            return [self[i] for i in range(self.table_rows if rows is None else len(rows))[item]]
        if rows is None:
            item = range(self.table_rows)[item]
            rows = self._rows = cast("list[DatRecord | None]", [None] * self.table_rows)
        if (row := rows[item]) is None:
            position = item if item >= 0 else len(rows) + item
            row = rows[position] = _DeferredDatRecord(self, position)
        return row

    def release_rows(self) -> None:
        """Break the row-to-table cycle after export without filling unread slots."""
        self.generation += 1
        self.index.clear()
        if self._rows is None:
            self._rows = []
        else:
            self._rows.clear()
        self.__dict__.pop("table_data", None)
        self._file_raw = b""
        self.file_length = self.data_offset = self.table_length = 0
        self.table_rows = self.table_record_length = 0

    def one(self, column: str, key: IndexKey) -> DatRecord:
        """Require one match without adding missing keys to the index.

        Returns:
            The sole matching row.

        Raises:
            KeyError: No matching row exists.
        """
        self.ensure_index(column)
        rows = self.index[column].get(key)
        if not rows:
            raise KeyError(f"No {column}={key!r} in {self.file_name}")
        return rows.only()

    def _index_columns(self, column: str | Iterable[str] | None) -> Iterable[str]:
        if column is None:
            return self.specification.columns_unique
        return (column,) if isinstance(column, str) else column

    def _unpack_rows(self, slot: _ColumnCast | None = None) -> Iterator[tuple[int | float, ...]]:
        if not self.table_rows:
            return iter(())
        # A column scan and a full row scan both stride over any unknown trailing fields.
        layout = self._plan.row if slot is None else slot.cast.layout
        offset = 0 if slot is None else slot.offset
        padding = self.table_record_length - offset - layout.size
        if offset or padding:
            layout = struct.Struct(f"<{offset}x{layout.format[1:]}{padding}x")
        data = memoryview(self._file_raw)[self._table_offset : self.data_offset]
        return layout.iter_unpack(data)

    def _raw_column(self, slot: _ColumnCast) -> Iterable[object]:
        if slot.cast.kind is CastType.VALUE:
            return starmap(_scalar, self._unpack_rows(slot))
        if slot.field.type == "ref|string":
            return (
                self._read_string(self._pointer_start(_int_value(offset)))[0]
                for (offset,) in self._unpack_rows(slot)
            )
        return (_unwrap(self.raw_cell(i, slot.column)) for i in range(self.table_rows))

    def _index_rows(self, name: str, slot: _ColumnCast, lookup: _Index, *, raw: bool) -> None:
        matches = enumerate(self._raw_column(slot)) if raw else ((row, row[name]) for row in self)
        multiple = is_list_field_type(slot.field.type)
        for row, value in matches:
            if not multiple:
                lookup[_index_key(value)].append(row)
            elif not raw or value is not None:
                if not _is_sequence(value):
                    raise TypeError("List field index value is not a sequence")
                for key in dict.fromkeys(value):
                    lookup[_index_key(key)].append(row)

    def _index_relation(self, slot: _ColumnCast, lookup: _Index) -> None:
        # Distinct raw IDs can resolve to the same owner or null. Append in
        # source order so interleaved rows stay in order after resolution.
        buckets: dict[int | float, IndexResult] = {}
        resolve = self.deferred_relations[slot.column]
        for i, (key,) in enumerate(self._unpack_rows(slot)):
            bucket = buckets.get(key)
            if bucket is None:
                raw = _scalar(key)
                owner = _index_key(resolve(raw)) if raw is not None else None
                bucket = buckets[key] = lookup[owner]
            bucket.add_position(i)

    def build_index(
        self, column: str | Iterable[str] | None = None, *, readonly: bool = False
    ) -> None:
        """Rebuild the specified indexes or all unique indexes, including aliases."""
        columns = {self.resolve_alias(name) for name in self._index_columns(column)}
        scan = readonly and self.file_length > 0 and self._defer_cells and not self.use_dat_value
        for name in columns:
            lookup: _Index = defaultdict(partial(IndexResult, self, name))
            slot = self.column_plan(name)
            unique = name in self.specification.columns_unique
            scalar = scan and slot.cast.kind is CastType.VALUE and not unique
            related = slot.column in self.deferred_relations
            if scalar and related and slot.field.key and not slot.field.key_id:
                self._index_relation(slot, lookup)
            else:
                # A lazy unique key is always the original ID, even after resolution.
                raw = (unique and self.auto_build_index == "lazy") or (scalar and not related)
                self._index_rows(name, slot, lookup, raw=raw)
            self.index[name] = lookup
        for alias, target in self._aliases.items():
            if target in columns:
                self.index[alias] = self.index[target]

    def ensure_readonly_relation_index(self, name: str) -> None:
        """Scan scalar indexes on unedited tables without opening unrelated rows."""
        if name not in self.index:
            self.build_index(name, readonly=True)

    def ensure_index(self, column: str | Iterable[str] | None = None) -> None:
        """Build only missing indexes, preserving cached lookups."""
        if isinstance(column, str) and column in self.index:
            return
        missing = [name for name in self._index_columns(column) if name not in self.index]
        if missing:
            self.build_index(missing)

    def _pointer_start(self, relative: int) -> int:
        if relative < len(DAT_FILE_MAGIC_NUMBER):
            raise ValueError(f"{self.file_name}: pointer {relative} overlaps the DAT separator")
        return self.data_offset + relative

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
        data: tuple[int | float, ...] | None = None,
    ) -> CastResult:
        """Read one cell, retaining offsets and parent links only in DatValue mode.

        Returns:
            The decoded cell value.

        Raises:
            ValueError: A pointer offset or field specification is invalid.
        """
        if cell.kind is CastType.STRING:
            return self._cast_string(spec, offset, parent)
        if data is None:
            data = _unpack_values(cell.layout, self._file_raw, offset)
        if cell.kind is CastType.VALUE:
            value = _scalar(data[0])
            return (
                DatValue(value, offset, cell.layout.size, parent, spec)
                if self.use_dat_value
                else value
            )
        count = _int_value(data[0])
        if not self.use_dat_value and cell.kind is CastType.LIST and not count:
            return []
        target = cell.target
        if target is None:
            raise ValueError(f"Missing pointer target for {spec.name}")
        start = (
            self._pointer_start(_int_value(data[-1]))
            if cell.kind is not CastType.LIST or count
            else 0
        )
        node = self._dat_node(spec, cell, offset, parent, data)
        if cell.kind is CastType.LIST:
            return self._cast_list(spec, target, start, count, node)
        child = self._cast_from_spec(spec, target, start, node)
        if node is None:
            return child
        node.target = _dat_value(child)
        return node

    def _cast_string(self, spec: SpecField, offset: int, parent: DatValue | None) -> CastResult:
        text, size = self._read_string(offset)
        return DatValue(text, offset, size, parent, spec) if self.use_dat_value else text

    def _dat_node(
        self,
        spec: SpecField,
        cell: Cast,
        offset: int,
        parent: DatValue | None,
        data: tuple[int | float, ...],
    ) -> DatValue | None:
        if not self.use_dat_value:
            return None
        pointer = (
            tuple(_int_value(value) for value in data)
            if cell.kind is CastType.LIST
            else _int_value(data[0])
        )
        return DatValue(pointer, offset, cell.layout.size, parent, spec)

    def _cast_list(
        self,
        spec: SpecField,
        target: Cast,
        start: int,
        count: int,
        node: DatValue | None,
    ) -> CastResult:
        layout = target.layout
        end = start + count * layout.size
        if count and end > len(self._file_raw):
            raise struct.error(f"Truncated list {spec.name} in {self.file_name}")
        if node is None and target.kind is CastType.VALUE:
            if count == 1:
                return [_scalar(_unpack_values(layout, self._file_raw, start)[0])]
            code = layout.format[1:]
            if code.endswith("x"):
                # The foreign key layout skips one padding word per row ID.
                data = memoryview(self._file_raw)[start:end]
                rows: Iterator[tuple[int]] = layout.iter_unpack(data)
                return [None if key in _NULL_VALUES else key for (key,) in rows]
            values: tuple[int | float, ...] = struct.unpack_from(
                f"<{count}{code}", self._file_raw, start
            )
            if code not in _NULL_CODES:
                return list(values)
            return [None if value in _NULL_VALUES else value for value in values]
        children: list[DatCell] = [
            self._cast_from_spec(spec, target, start + i * layout.size, node) for i in range(count)
        ]
        if node is None:
            return children
        node.target = [_dat_value(value) for value in children]
        return node

    def raw_cell(self, rowid: int, column: int) -> CastResult:
        """Read the original value of a deferred cell, even after resolving its key.

        Returns:
            The decoded raw cell value.

        Raises:
            ValueError: Deferred cells are not enabled.
            IndexError: The row index is out of range.
        """
        if not self._defer_cells:
            raise ValueError("Access to original cells requires defer_cells=True")
        if not 0 <= rowid < self.table_rows:
            raise IndexError(rowid)
        slot = self._plan.columns[column]
        offset = self._table_offset + rowid * self.table_record_length + slot.offset
        if slot.cast.kind is CastType.VALUE and not self.use_dat_value:
            return _scalar(_unpack_values(slot.cast.layout, self._file_raw, offset)[0])
        return self._cast_from_spec(slot.field, slot.cast, offset)

    def iter_values(self) -> Iterator[list[DatCell]]:
        """Scan physical rows without populating the random-access row cache.

        Returns:
            Rows in client order, retaining edits and any configured relations.
        """
        deferred = self._defer_cells and "table_data" not in vars(self)
        if deferred and not self.use_dat_value and not self.deferred_relations:
            return self._decode_rows()
        return map(list, self)

    def _decode_rows(self) -> Iterator[list[DatCell]]:
        generation = self.generation
        plan = self._plan
        casts = plan.columns if self.use_dat_value else plan.pointers
        nullable = () if self.use_dat_value else plan.nullable
        strings: dict[int, str] = {}
        for i, values in enumerate(self._unpack_rows()):
            if (cached := self._scan_row(i, generation)) is not None:
                yield list(cached)
                continue
            offset = self._table_offset + i * self.table_record_length
            row: list[DatCell] = [None] * len(plan.columns) if self.use_dat_value else list(values)
            for position in nullable:
                if values[position] in _NULL_VALUES:
                    row[position] = None
            for slot in casts:
                try:
                    self._assign_cell(row, slot, values, strings, offset)
                except Exception:
                    warnings.warn(
                        f"Failed to cast {slot.field.name} at offset {offset + slot.offset} in {self.file_name}",
                        stacklevel=2,
                    )
                    raise
            yield row

    def _assign_cell(
        self,
        row: list[DatCell],
        slot: _ColumnCast,
        values: tuple[int | float, ...],
        strings: dict[int, str],
        offset: int,
    ) -> None:
        column, spec, cell, relative, parts = slot
        # The client reuses string offsets, especially for empty labels.
        if not self.use_dat_value and spec.type == "ref|string":
            start = self._pointer_start(_int_value(values[parts.start]))
            if start not in strings:
                strings[start] = self._read_string(start)[0]
            row[column] = strings[start]
            return
        if not self.use_dat_value and cell.kind is CastType.LIST:
            # The count and offset occupy a single output column.
            del row[column + 1]
            if not values[parts.start]:
                row[column] = []
                return
        row[column] = self._cast_from_spec(spec, cell, offset + relative, data=values[parts])

    def _data_start(self) -> int:
        """Prefer the schema boundary; fall back to aligned separators for wider rows.

        Returns:
            The byte offset where variable data begins.

        Raises:
            ValueError: The data separator could not be found.
        """
        start = self._table_offset
        # A numeric cell can end in 0xbb, overlapping the eight-byte separator.
        expected = start + self.cast_size * self.table_rows
        if self._file_raw.startswith(DAT_FILE_MAGIC_NUMBER, expected):
            return expected
        if not self.table_rows:
            raise ValueError(f'Did not find data magic number in empty table "{self.file_name}"')
        offset = self._file_raw.find(DAT_FILE_MAGIC_NUMBER, start)
        while offset >= 0:
            if (offset - start) % self.table_rows == 0:
                return offset
            offset = self._file_raw.find(DAT_FILE_MAGIC_NUMBER, offset + 1)
        raise ValueError(f'Did not find data magic number in "{self.file_name}"')

    def read(self, raw: bytes | BytesIO) -> list[DatRecord]:
        self.load(raw)
        return self.table_data

    def load(self, raw: bytes | BytesIO) -> None:
        """Load binary rows without forcing eager decoding."""
        try:
            self._populate(raw)
        except BaseException:
            self.release_rows()
            raise

    def _populate(self, raw: bytes | BytesIO) -> None:
        if isinstance(raw, BytesIO):
            raw = raw.read()
        self._file_raw = raw
        self.table_rows = struct.unpack_from("<I", raw)[0]
        self.file_length = len(raw)
        self.data_offset = self._data_start()
        self.table_length = self.data_offset - self._table_offset
        self.table_record_length = self.table_length // self.table_rows if self.table_rows else 0
        width = self.table_record_length
        if self.table_rows and (
            not width
            or width < self.cast_size
            or (width > self.cast_size and not self._allow_trailing_columns)
        ):
            raise SpecificationError(
                SpecificationError.ERRORS.RUNTIME_ROWSIZE_MISMATCH,
                f'"{self.file_name}": Specification row size {self.cast_size} vs real size {self.table_record_length}',
            )
        self.generation += 1
        self.index.clear()
        self.__dict__.pop("table_data", None)
        self._rows = None
        if not self._defer_cells:
            self._rows = [
                self._row_type(self, i, values) for i, values in enumerate(self._decode_rows())
            ]
            self._file_raw = b""
        if self.auto_build_index is True:
            self.build_index()


@final
class DatFile(AbstractFileReadOnly[Table]):
    """Bind the compiled schema to a physical file and expose its rows."""

    def __init__(self, file_name: str, specification: Specification | None) -> None:
        self._file_name = file_name
        self.reader: Table | None = None
        self.specification = specification

    @override
    def _read(self, buffer: ReadBuffer, *_args: object, **options: object) -> Table:
        use_dat_value = options.pop("use_dat_value", True)
        if not isinstance(use_dat_value, bool):
            msg = "use_dat_value must be a bool"
            raise TypeError(msg)
        raw_auto_build_index = options.pop("auto_build_index", False)
        auto_build_index: bool | Literal["lazy"]
        if isinstance(raw_auto_build_index, bool):
            auto_build_index = raw_auto_build_index
        elif raw_auto_build_index == "lazy":
            auto_build_index = "lazy"
        else:
            msg = "auto_build_index must be a bool or 'lazy'"
            raise TypeError(msg)
        x64 = options.pop("x64", False)
        if not isinstance(x64, bool):
            msg = "x64 must be a bool"
            raise TypeError(msg)
        defer_relations = options.pop("defer_relations", False)
        if not isinstance(defer_relations, bool):
            msg = "defer_relations must be a bool"
            raise TypeError(msg)
        defer_cells = options.pop("defer_cells", False)
        if not isinstance(defer_cells, bool):
            msg = "defer_cells must be a bool"
            raise TypeError(msg)
        allow_trailing_columns = options.pop("allow_trailing_columns", False)
        if not isinstance(allow_trailing_columns, bool):
            msg = "allow_trailing_columns must be a bool"
            raise TypeError(msg)
        validate_options("Table", options, _TableOptions)
        self.reader = None
        reader = Table(
            self._file_name,
            use_dat_value=use_dat_value,
            specification=self.specification,
            auto_build_index=auto_build_index,
            x64=x64,
            defer_relations=defer_relations,
            defer_cells=defer_cells,
            allow_trailing_columns=allow_trailing_columns,
        )
        reader.load(buffer.read())
        self.reader = reader
        return reader


def _required_reader(file_name: str, file: DatFile) -> Table:
    reader = file.reader
    if reader is None:
        raise SpecificationError(
            SpecificationError.ERRORS.RUNTIME_MISSING_SPECIFICATION,
            f'No reader for "{file_name}"',
        )
    return reader


class _ReaderOptions(TypedDict, total=False):
    raise_error_on_missing_relation: bool
    specification: Specification | None
    language: Language | None
    path_or_file_system: str | FileSystem | None
    files: Iterable[str] | None
    files_shortcut: bool
    instance_options: Mapping[str, object] | None
    read_options: Mapping[str, object] | None
    relation_columns: RelationColumns | None
    defer_relations: bool


@dataclass(frozen=True, slots=True)
class _ReaderConfig:
    raise_error_on_missing_relation: bool = False
    specification: Specification | None = None
    language: Language | None = None
    path_or_file_system: str | FileSystem | None = None
    files: Iterable[str] | None = None
    files_shortcut: bool = True
    instance_options: Mapping[str, object] | None = None
    read_options: Mapping[str, object] | None = None
    relation_columns: RelationColumns | None = None
    defer_relations: bool = False

    @classmethod
    def from_options(cls, options: Mapping[str, object]) -> _ReaderConfig:
        validate_options("RelationalReader.__init__", options, _ReaderOptions)
        values = dict(options)
        return cls(
            raise_error_on_missing_relation=cast(
                "bool", values.get("raise_error_on_missing_relation", False)
            ),
            specification=cast("Specification | None", values.get("specification")),
            language=cast("Language | None", values.get("language")),
            path_or_file_system=cast("str | FileSystem | None", values.get("path_or_file_system")),
            files=cast("Iterable[str] | None", values.get("files")),
            files_shortcut=cast("bool", values.get("files_shortcut", True)),
            instance_options=cast("Mapping[str, object] | None", values.get("instance_options")),
            read_options=cast("Mapping[str, object] | None", values.get("read_options")),
            relation_columns=cast("RelationColumns | None", values.get("relation_columns")),
            defer_relations=cast("bool", values.get("defer_relations", False)),
        )


@final
class RelationalReader(AbstractFileCache[DatFile, Table]):
    """Resolve foreign keys to rows and enum values to game constants.

    Supply relation_columns to follow only selected keys per logical DAT table.
    With defer_relations, each cell resolves on first access. Raw indexes remain
    available for lookups by row ID in either mode.
    """

    FILE_TYPE: type[DatFile] | None = DatFile

    def __init__(self, **options: object) -> None:
        config = _ReaderConfig.from_options(options)
        self.raise_error_on_missing_relation = config.raise_error_on_missing_relation
        self._relation_columns: RelationColumns | None = config.relation_columns
        self._defer_relations = config.defer_relations
        self._tables: dict[str, Table | None] = {}
        specification = config.specification if config.specification is not None else load()
        self.specification = specification
        self._language: Language | None = config.language
        super().__init__(
            config.path_or_file_system,
            config.files,
            files_shortcut=config.files_shortcut,
            instance_options={
                **(config.instance_options or {}),
                "specification": specification,
            },
            read_options=config.read_options,
        )

    @override
    def __getitem__(self, item: str) -> Table:
        """Resolve a logical table name (or an exact client path) and read it.

        Returns:
            The loaded table instance.

        Raises:
            RuntimeError: The table cannot be resolved.
        """
        if (cached := self._tables.get(item)) is not None:
            return cached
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
        self._tables[item] = table.reader
        return table.reader

    @override
    def _get_read_args(self, file_name: str) -> dict[str, object]:
        options = super()._get_read_args(file_name)
        options["x64"] = table_is_64bit(file_name)
        options["defer_relations"] = self._defer_relations
        return options

    @override
    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        return {**self.instance_options, "file_name": file_name.rsplit("/", 1)[-1]}

    def _missing(self, message: str, cause: Exception | None = None) -> None:
        if self.raise_error_on_missing_relation:
            raise SpecificationError(
                SpecificationError.ERRORS.RUNTIME_MISSING_FOREIGN_KEY, message
            ) from cause
        warnings.warn(message, SpecificationWarning, stacklevel=2)

    def _target(self, file_name: str, spec: SpecField) -> EnumLookup | Table | None:
        if spec.enum:
            constant = getattr(self.specification.constants, spec.enum, None)
            if isinstance(constant, NumericEnumMeta):
                return constant
            msg = f"{file_name}.{spec.name}->enum: unknown enum {spec.enum!r}"
            raise SpecificationError(SpecificationError.ERRORS.INVALID_ENUM_NAME, msg)
        if not spec.key:
            return None

        name = spec.key
        if name in self._tables:
            table = self._tables[name]
        else:
            try:
                table = self[name]
            except FileNotFoundError as exc:
                self._missing(f"Missing table {name} referenced by {file_name}.{spec.name}", exc)
                self._tables[name] = None
                return None
        if table is not None and spec.key_id:
            table.ensure_index(spec.key_id)
        return table

    def _resolve(self, value: DatCell, spec: SpecField, target: EnumLookup | Table) -> DatCell:
        """Resolve leaves in a raw cell or its DatValue metadata tree.

        Returns:
            The resolved cell value.
        """
        if value is None:
            return None
        if isinstance(value, DatValue):
            return self._resolve_value(value, spec, target)
        if isinstance(value, list):
            return [self._resolve(item, spec, target) for item in value]
        if isinstance(target, Table):
            return self._resolve_table(value, spec, target)
        if spec.enum:
            return self._resolve_enum(value, spec, target)
        return None

    def _resolve_value(
        self, value: DatValue, spec: SpecField, target: EnumLookup | Table
    ) -> DatValue:
        if value.child is not None:
            if self._resolve(value.child, spec, target) is None:
                raise TypeError("Child value resolved to nothing")
        elif value.children is not None:
            for child in value.children:
                if self._resolve(child, spec, target) is None:
                    raise TypeError("Child value resolved to nothing")
        else:
            if isinstance(value.value, tuple):
                raise TypeError("Cannot resolve a pointer offset tuple")
            value.value = self._resolve(value.value, spec, target)
        return value

    def _resolve_table(self, value: DatCell, spec: SpecField, target: Table) -> DatCell:
        if spec.key_id:
            rows = target.index[spec.key_id].get(_index_key(value))
            if rows:
                return rows
            self._missing(f"No row with {spec.key_id}={value!r} in {target.file_name}")
            return None
        if type(value) is not int:
            raise TypeError("Row index must be an integer")
        index = value - spec.key_offset
        if 0 <= index < target.table_rows:
            return target[index]
        self._missing(f"No row at index {index} in {target.file_name}")
        return None

    def _resolve_enum(self, value: DatCell, spec: SpecField, target: EnumLookup) -> DatCell:
        try:
            if not isinstance(value, (int, str)) or isinstance(value, bool):
                raise TypeError("Enum value must be an int or str")
            return target[value]
        except (KeyError, ValueError) as exc:
            self._missing(f"Unknown value {value} for {spec.enum}", exc)
        return None

    def _deferred_value(self, file_name: str, spec: SpecField, value: DatCell) -> DatCell:
        raw: object = _unwrap(value)
        if raw is None or raw == []:
            return value
        target = self._target(file_name, spec)
        return value if target is None else self._resolve(value, spec, target)

    def _apply_relations(self, file_name: str, reader: Table) -> None:
        selected = self._relation_columns
        included = (
            None
            if selected is None
            else {reader.resolve_alias(key) for key in selected.get(table_key(file_name), ())}
        )
        for name, spec in reader.specification.fields.items():
            self._apply_relation(file_name, reader, name, spec, included)

    def _apply_relation(
        self,
        file_name: str,
        reader: Table,
        name: str,
        spec: SpecField,
        included: set[str] | None,
    ) -> None:
        if not spec.key and not spec.enum:
            return
        if spec.key and included is not None and name not in included:
            return
        self.specification.validate_relation(file_name, spec)
        index = reader.table_columns[name]
        if self._defer_relations:
            reader.deferred_relations[index] = partial(self._deferred_value, file_name, spec)
            return
        target = self._target(file_name, spec)
        if target is None:
            return
        for row in reader:
            try:
                row[index] = self._resolve(row[index], spec, target)
            except SpecificationError as exc:
                raise SpecificationError(
                    exc.code, f"{file_name} row {row.rowid} column {name}: {exc.msg}"
                ) from exc

    @override
    def _after_load(self, file_name: str, file: DatFile) -> None:
        """Register lazy column resolvers or resolve the cached rows immediately.

        Raises:
            RuntimeError: Raised when the operation cannot complete.
        """
        aliases = len(self._tables)
        try:
            self._apply_relations(file_name, _required_reader(file_name, file))
        except BaseException:
            # The cache registered this file before resolving relations. A completed
            # child may point back to it, so undo all files and aliases added since.
            while len(self._tables) > aliases:
                key, table = self._tables.popitem()
                if key in self._tables:
                    raise RuntimeError("Table rollback did not remove a key") from None
            discarded: set[int] = set()
            while file_name in self.open_files:
                _, entry = self.open_files.popitem()
                discarded.add(id(entry.reader))
            # A reentrant lookup can fill a cached miss without adding a key.
            # Only a former miss can now reference one of the discarded readers.
            for alias, table in self._tables.items():
                if id(table) in discarded:
                    self._tables[alias] = None
            raise
