"""Support for .dat file format.

.dat files can be found in Data/ and are read by :class:`DatFile`.
Unfortunately, there is no magic keyword for identifying the GGG .dat format,
so advise caution when trying to read dat files.

The GGG .dat format uses a fixed-width table and a variable-length data section.
In the fixed-width table, the number of rows is defined, however, the data
format stored has to be reverse-engineered and is currently not stored in the
file itself.
The data is a continuous amount of binary data; reading values form there is
generally done by pointers (int) or list pointers (size, int) from the
table-data.

.. todo::

    * DatValue.get_value might hit the python recursion limit, but it is not a
      problem for any of the actual dat files.
    * Update RR with the new indexing

Public API
-------------------------------------------------------------------------------

.. autoclass:: DatFile

.. autoclass:: RelationalReader

Internal API
-------------------------------------------------------------------------------

.. autoclass:: Table

.. autoclass:: DatValue
"""

import struct
import warnings
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from enum import Enum, IntEnum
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
    VirtualField,
)
from PyPoE.game.schemas.poe1 import stable as stable
from PyPoE.support.decorators import deprecated, doc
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

RelationColumns: TypeAlias = Mapping[TableName, Collection[ColumnName]]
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


ZippedCells: TypeAlias = Iterator[tuple[DatCell, ...]]
"""Values of a ``zip`` virtual field; the columns are zipped lazily."""


class CastType(IntEnum):
    """How the cell of a column is stored in the fixed width table."""

    VALUE = 1
    STRING = 2
    POINTER_LIST = 3
    POINTER = 4
    POINTER_SELF = 5
    POINTER_OUT = 6


class Cast(NamedTuple):
    """One struct cast of a column cell.

    ``STRING`` casts are read from the data section and have no fixed width
    representation, so they carry an empty layout (``0`` and ``""``). They are
    never used to unpack table data.
    """

    kind: CastType
    """Kind of value the cast produces."""
    size: DataSize
    """Size of the cast in bytes."""
    code: str
    """Struct format code of the cast."""


class ColumnInfo(TypedDict):
    """Layout information of a single column of a table."""

    index: ColumnIndex
    """Position of the column within a row."""
    section: SpecField
    """Specification field the column was read with."""


def _zip_cells(column: ColumnName, values: list[DatCell]) -> ZippedCells:
    """Zip the list values of a ``zip`` virtual field."""
    columns: list[list[DatCell]] = []
    for value in values:
        if not isinstance(value, list):
            raise TypeError(f'Virtual field "{column}" requires list columns')
        columns.append(value)
    return zip(*columns, strict=False)


class DatValue:
    """
    Representation of a value found in a dat file.

    DatValue instances are created by reading or writing a DatValue and should
    not be directly be created. The purpose of DatValues is to keep information
    regarding the placement of the value in the respective DatFile intact.



    Support for built-ins:

    DatValue do support comparison, however is it performed on the dereferenced
    value it holds, not the equality of the dat value itself.

    This means generally DatValues can be compared to anything, the actual
    comparison is however performed depending on the data type.

    Example 1: dat_value < 0

    * works if the dat_value holds an integer
    * raises TypeError if it holds a list

    Example 2: dat_value1 < dat_value2

    * works if both dat values have the same or comparable types
    * raises TypeError if one holds a list, and the other an integer


    Dev notes:
    Must keep the init
    """

    # Very important to cut down the cost of class creation
    # In some dat files we may be creating millions of instances, simply using
    # slots can make a significant difference (~35% speedup)
    __slots__ = [
        "value",
        "size",
        "offset",
        "parent",
        "specification",
        "_target",
    ]

    value: DatCell | DataPointer | None
    size: DataSize | None
    offset: DataOffset | None
    parent: Union["DatValue", "Table", None]
    specification: SpecField | None
    _target: Union["DatValue", list["DatValue"], None]

    def __init__(
        self,
        value: DatCell | DataPointer | None = None,
        offset: DataOffset | None = None,
        size: DataSize | None = None,
        parent: Union["DatValue", "Table", None] = None,
        specification: SpecField | None = None,
    ) -> None:
        self.value = value
        self.size = size
        self.offset = offset
        self.parent = parent
        self.specification = specification
        self._target = None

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

    def __repr__(self):
        # TODO: iterative vs recursive?
        if self.is_pointer:
            return repr(self.child)
        elif self.is_list:
            children = self.children
            if children is None:
                return "DatValue([])"
            return repr([repr(dv) for dv in children])
        else:
            return "DatValue(" + repr(self.value) + ")"

    def __lt__(self, other):
        if not isinstance(other, DatValue):
            return self.get_value() < other

        return self.get_value() < other.get_value()

    def __le__(self, other):
        if not isinstance(other, DatValue):
            return self.get_value() <= other

        return self.get_value() <= other.get_value()

    def __eq__(self, other):
        if not isinstance(other, DatValue):
            return self.get_value() == other

        return self.get_value() == other.get_value()

    def __ne__(self, other):
        if not isinstance(other, DatValue):
            return self.get_value() != other

        return self.get_value() != other.get_value()

    def __gt__(self, other):
        if not isinstance(other, DatValue):
            return self.get_value() > other

        return self.get_value() > other.get_value()

    def __ge__(self, other):
        if not isinstance(other, DatValue):
            return self.get_value() >= other

        return self.get_value() >= other.get_value()

    # Properties

    def _get_data_size(self):
        """
        Retrieves size of the data held by the current instance in the data
        section.

        Returns
        -------
        int
            size of data


        Raises
        ------
        TypeError
            If performed on DatValue instances without data
        """
        if self.is_list:
            value = self.value
            children = self.children
            child_size = children[0].size if children else None
            if isinstance(value, tuple) and child_size is not None:
                size = child_size * value[0]
            else:
                size = 0
        elif self.is_pointer:
            child = self.child
            if child is None or child.size is None:
                raise TypeError("Pointer value has no target size")
            size = child.size
        else:
            raise TypeError("Only supported on DatValue instances with data (lists, pointers)")
        return size

    def _get_data_start_offset(self):
        """
        Retrieves the start offset of the data held by the current instance in
        the data section.

        Returns
        -------
        int
            start offset of data


        Raises
        ------
        TypeError
            If performed on DatValue instances without data
        """
        value = self.value
        if self.is_list:
            if not isinstance(value, tuple):
                raise TypeError("List value has no data pointer")
            return value[1]
        elif self.is_pointer:
            if not isinstance(value, int):
                raise TypeError("Pointer value has no offset")
            return value
        else:
            raise TypeError("Only supported on DatValue instances with data (lists, pointers)")

    def _get_data_end_offset(self):
        """
        Retrieves the end offset of the data held by the current instance in the
        data section.

        Returns
        -------
        int
            end offset of data


        Raises
        ------
        TypeError
            If performed on DatValue instances without data
        """
        return self._get_data_start_offset() + self._get_data_size()

    def _is_data(self):
        """
        Whether this DatValue instance is data or not.

        Returns
        -------
        bool
        """
        return self.parent is not None

    def _has_data(self):
        """
        Whether this DatValue instance has data or not; this applies to types
        that hold a pointer.

        Returns
        -------
        bool
        """
        return self.is_list or self.is_pointer

    def _is_list(self):
        """Whether this DatValue instance is a list."""
        return isinstance(self._target, list)

    def _is_pointer(self):
        """Whether this DatValue instance is a pointer."""
        return isinstance(self._target, DatValue)

    def _is_parsed(self):
        """
        Whether this DatValue instance is parsed (i.e. non bytes).

        Returns
        -------
        bool
        """
        return not isinstance(self.value, bytes)

    data_size = property(fget=_get_data_size)
    data_start_offset = property(fget=_get_data_start_offset)
    data_end_offset = property(fget=_get_data_end_offset)
    is_data = property(fget=_is_data)
    has_data = property(fget=_has_data)
    is_list = property(fget=_is_list)
    is_pointer = property(fget=_is_pointer)
    is_parsed = property(fget=_is_parsed)

    # Public

    def get_value(self):
        """
        Returns the value that is held by the DatValue instance. This is done
        recursively, i.e. pointers will be dereferenced accordingly.

        This means if you want the actual value of the DatValue, you should
        probably access the value attribute instead.


        If this DatValue instance is a list, this means a python list of items
        will be returned.
        If this DatValue instance is a pointer, this means whatever value the
        child of this instance holds will be returned.
        Otherwise the value of the DatValue instance itself will be returned.

        Note, that values may be nested i.e. if a list contains a list, a
        nested list will be returned accordingly.

        Returns
        -------
        object
            the dereferenced value
        """
        if self.is_pointer:
            child = self.child
            if child is None:
                raise TypeError("Pointer value has no target")
            return child.get_value()
        elif self.is_list:
            children = self.children
            if children is None:
                raise TypeError("List value has no children")
            return [dv.get_value() for dv in children]
        else:
            return self.value


class ColumnInfoAccessor(Protocol):
    """The part of a column layout a record reads."""

    def __getitem__(self, key: Literal["index"], /) -> ColumnIndex: ...


class FileSpecAccessor(Protocol):
    """The part of a table specification a record reads."""

    def __getitem__(self, key: Literal["virtual_fields"], /) -> Mapping[str, VirtualField]: ...


class DatRecordParent(Protocol):
    """The reader surface a :class:`DatRecord` depends on."""

    @property
    def file_name(self) -> str: ...

    @property
    def table_columns(self) -> Mapping[str, ColumnInfoAccessor]: ...

    @property
    def specification(self) -> FileSpecAccessor: ...


class DatRecord(list):
    """
    Attributes
    ----------
    parent :  Table
        The parent Table instance this DatRecord instance belongs to
    rowid :  RowId
        The rowid of this DatRecord instance
    """

    __slots__ = ["parent", "rowid"]

    parent: DatRecordParent
    rowid: RowId

    def __init__(self, parent: DatRecordParent, rowid: int):
        """
        Parameters
        ----------
        parent :  Table
            The parent Table instance this DatRecord instance belongs to
        rowid :  int
            The rowid of this DatRecord instance
        """
        list.__init__(self)
        self.parent = parent
        self.rowid = RowId(rowid)

    def __getitem__(self, item):
        if isinstance(item, str):
            if item in self.parent.table_columns:
                value = list.__getitem__(self, self.parent.table_columns[item]["index"])
                if isinstance(value, DatValue):
                    value = value.get_value()
                return value
            elif item in self.parent.specification["virtual_fields"]:
                field = self.parent.specification["virtual_fields"][item]
                value = [self[fn] for fn in field["fields"]]
                if field["zip"]:
                    value = zip(*value, strict=False)
                if field["alias"]:
                    value = next(filter(lambda v: v is not None, value), None)
                return value
            else:
                raise KeyError(
                    f"No column {item!r} in table {self.parent.file_name!r} row {self.rowid}"
                )

        if item == 0:
            # rr.index has a different shape depending on if a column is marked as unique in the schema.
            # this is a common source of bugs (changes in the upstream schema require exporter code changes)
            warnings.warn(
                "Cell 0 of a DatRecord row has been requested - may need to remove "
                "the `[0]` from a `rr[<table>].index[<col>][<val>][0]` access",
                SpecificationWarning,
            )
        return list.__getitem__(self, item)

    def __repr__(self):
        stuff = ["{%s: %s}" % (k, self[i]) for i, k in enumerate(self.parent.table_columns)]
        return "[%s]" % ", ".join(stuff)

    """def find_all(self, key, value):
        row_index = self._get_column_index(key)
        values = []
        for row in self:
            if row[row_index] == value:
                values.append(value)
        return values"""

    def __hash__(self):
        return hash((self.parent.file_name, self.rowid))

    def __eq__(self, other):
        if isinstance(other, DatRecord):
            return self.parent.file_name == other.parent.file_name and self.rowid == other.rowid
        elif isinstance(other, IndexResult):
            return other.only() == self
        return False

    def iter(self):
        """
        Iterates over the DatRecord and returns key, value and index

        Yields
        ------
        str
            key
        object
            the value
        int
            index
        """
        for index, key in enumerate(self.parent.table_columns):
            yield key, self[key], index

    def keys(self):
        """

        Returns
        -------

        """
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
    """
    Wrapper class for results of looking up values via Table.index

    The wrapper behaves as a single record when accessed by column name (string
    key) or via record-like attributes (.rowid, .parent, .iter(), .keys()).
    If the wrapper holds more than one record, this access will raise a
    KeyError.

    The wrapper behaves as a list of records when iterated or accessed by
    integer index.

    The intent of this class is to make adding @unique to a
    column a non-breaking change. Previously, Table.index[column][key] returned a single row if
    the column was marked as unique, and a list otherwise. This meant that marking a column as
    unique in the schema broke any code indexing on that column, as it would have expected to
    receive a list but instead received a single row.
    """

    __slots__ = ["_reader", "_column"]

    def __init__(self, reader: "Table", column: ColumnName):
        super().__init__()
        self._reader = reader
        self._column = column

    def only(self) -> DatRecord:
        """
        Returns the sole DatRecord or raises KeyError if there is not
        exactly one record.

        Returns
        -------
        DatRecord
            the sole record
        """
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
    """
    Attributes
    ----------
    _table_offset :  int
        Starting offset of table data in bytes
    _cast_table : dict[str, list[str, int]]
        Mapping of cast type to the corresponding struct
    type and the size
        of the cast in bytes
    auto_build_index : bool
        Whether the index is automatically build after reading
    x64 : bool
        Whether this the reader is running in 64 bit mode
    file_name :  str
        File name
    file_length :  int
        File length in bytes
    table_data : list[DatRecord[object]]
        List of rows containing DatRecord entries.
    table_length :  int
        Length of table in bytes
    table_record_length :  int
        Length of each record in bytes
    table_rows :  int
        Number of rows in table
    data_offset :  int
        Data section offset
    columns :  OrderedDict
        Shortened list of columns excluding intermediate columns
    columns_zip :  OrderedDict
        Shortened list of columns excluding zipped columns
    columns_all :  OrderedDict
        Complete list of columns, including all intermediate and virtual columns
    columns_data :  OrderedDict
        List of all columns directly derived from the data
    columns_unique:  OrderedDict
        List of all unique columns (which are also considered indexable)
    table_columns :  OrderedDict
        Used for mapping columns to indexes
    """

    _table_offset = 4
    _cast_table = {
        "bool": ["?", 1],
        "byte": ["b", 1],
        "ubyte": ["B", 1],
        "short": ["h", 2],
        "ushort": ["H", 2],
        "int": ["i", 4],
        "uint": ["I", 4],
        "long": ["q", 8],
        "ulong": ["Q", 8],
        "float": ["f", 4],
        "double": ["d", 8],
    }

    columns_unique: Mapping[str, SpecField]

    CastTypes = CastType

    def __init__(
        self,
        file_name,
        *args,
        use_dat_value=True,
        specification: Specification | None,
        auto_build_index=False,
        x64=False,
        defer_relations=False,
    ):
        """
        Parameters
        ----------
        file_name : str
            Name of the dat file
        use_dat_value : bool
            Whether to use :class:`DatValue` instances or values
        specification : Specification
            Specification to use
        auto_build_index : bool
            Whether to automatically build the index for unique columns after
            reading.
        x64 : bool
            Whether the reader should run in 64 bit mode for datc64 files.

        Raises
        ------
        errors.SpecificationError
            if the dat file is not in the specification
        """
        self.auto_build_index = auto_build_index
        self._row_type = _DeferredDatRecord if defer_relations else DatRecord
        self.deferred_relations: dict[int, Callable[[object], object]] = {}
        self.x64 = x64
        self.index: dict[ColumnName, IndexMap] = {}
        self.data_parsed = []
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

        # Prepare the casts
        self.table_columns: dict[ColumnName, ColumnInfo] = OrderedDict()
        self.cast_size: DataSize = 0
        self.cast_spec: list[tuple[SpecField, list[Cast]]] = []
        cast_row: list[str] = []
        for i, key in enumerate(self.specification.columns_data):
            k = self.specification.fields[key]
            self.table_columns[key] = {"index": ColumnIndex(i), "section": k}
            casts = []
            remainder = k.type
            while remainder:
                try:
                    remainder, cast_type = self._get_cast_type(remainder)
                except UnboundLocalError as e:
                    warnings.warn(f"{file_name}, field {k.name} has unknown cast type.")
                    raise e
                casts.append(cast_type)
            self.cast_size += casts[0][1]

            self.cast_spec.append((k, casts))
            cast_row.append(casts[0][2])

        self.cast_row: str = "<" + "".join(cast_row)

        for var in ("columns", "columns_all", "columns_zip", "columns_data", "columns_unique"):
            setattr(self, var, getattr(self.specification, var))

    def __iter__(self):
        return iter(self.table_data)

    def __getitem__(self, item):
        return self.table_data[item]

    def build_index(self, column=None):
        """
        Builds or rebuilds the index for the specified column.

        Indexed columns can be accessed though the instance variable index and
        will return a :class:`DatRecordIndex` instance which behaves as a single
        value for unique columns and a list for non-unique columns.

        For example:
        self.index[column_name][indexed_value]

        .. warning::
            This method only works for columns that are marked as unique in the
            specification.

        Parameters
        ----------
        column : str or Iterable or None
            if specified the index will the built for the specified column
            or iterable of columns
            if not specified, the index will be build for any 'unique' columns
            by default
        """
        aliases = {
            virtual.name: virtual.fields[0]
            for virtual in self.specification.virtual_fields.values()
            if virtual.alias and len(virtual.fields) == 1
        }
        inv_alias = defaultdict(list)
        for alias, field in aliases.items():
            inv_alias[field].append(alias)

        columns = set()
        if column is None:
            for column in self.columns_unique:
                columns.add(column)
        elif isinstance(column, str):
            columns.add(aliases.get(column, column))
        elif isinstance(column, Iterable):
            for c in column:
                columns.add(aliases.get(c, c))

        for column in columns:
            lookup: IndexMap = defaultdict(lambda column=column: IndexResult(self, column))
            self.index[column] = lookup
            for alias in inv_alias[column]:
                self.index[alias] = lookup

        for row in self:
            for column in columns:
                lookup = self.index[column]
                if self.specification.fields[column].type.startswith("ref|list"):
                    for key in row[column]:
                        lookup[key].append(row)
                else:
                    lookup[row[column]].append(row)

    def ensure_index(self, column=None):
        """Build the requested indexes only if they are not built yet."""
        if column is None:
            missing = [name for name in self.columns_unique if name not in self.index]
        elif isinstance(column, str):
            missing = [] if column in self.index else [column]
        elif isinstance(column, Iterable):
            missing = [name for name in column if name not in self.index]
        else:
            raise TypeError("column must be a string, an iterable of strings, or None")
        if missing:
            self.build_index(missing)

    def row_iter(self):
        """
        Returns
        -------
        iter
            Iterator over the rows
        """
        return iter(self.table_data)

    def column_iter(self):
        """
        Iterators over the columns

        Yields
        ------
        list
            Values per column
        """
        for ci, _column in enumerate(self.table_columns):
            yield [item[ci] for item in self]

    def _get_cast_type(self, caststr):
        size = None
        cast = None
        remainder = ""
        if caststr in self._cast_table:
            cast_type = self.CastTypes.VALUE
            size = self._cast_table[caststr][1]
            cast = self._cast_table[caststr][0]
        elif caststr == "string":
            cast_type = self.CastTypes.STRING
        elif caststr.startswith("ref|list|"):
            cast_type = self.CastTypes.POINTER_LIST
            if self.x64:
                size = 16
                cast = "QQ"
            else:
                size = 8
                cast = "II"
            remainder = caststr[9:]
        elif caststr.startswith("ref|"):
            if self.x64:
                size = 8
                cast = "Q"
            else:
                size = 4
                cast = "I"
            if caststr.startswith("ref|out"):
                cast_type = self.CastTypes.POINTER_OUT
                # Double the extracted size and duplicate the cast letter to extract two
                # bit-dependent values for size and pointer. The pointer is always zero
                # and will be discarded when reading.
                size *= 2
                cast *= 2
            elif caststr.startswith("ref|generic") or caststr.startswith("ref|self"):
                cast_type = self.CastTypes.POINTER_SELF
            else:
                cast_type = self.CastTypes.POINTER
                remainder = caststr[4:]
        return remainder, (cast_type, size, cast)

    def _cast_from_spec(
        self,
        specification: SpecField,
        casts: list[Cast],
        parent: "DatValue | None" = None,
        offset: DataOffset | None = None,
        data: tuple[int, ...] | None = None,
        queue_data: bool | None = None,
    ) -> "CastResult":
        if offset is None:
            offset = 0
        try:
            if casts[0][0] in (
                self.CastTypes.VALUE,
                self.CastTypes.POINTER_SELF,
                self.CastTypes.POINTER_OUT,
            ):
                ivalue = (
                    data[0]
                    if data
                    else struct.unpack(
                        "<" + casts[0][2], self._file_raw[offset : offset + casts[0][1]]
                    )[0]
                )

                if ivalue in (
                    -0x1010102,
                    0xFEFEFEFE,
                    -0x101010101010102,
                    0xFEFEFEFEFEFEFEFE,
                    0xFFFFFFFF,
                ):
                    ivalue = None

                if self.use_dat_value:
                    value = DatValue(ivalue, offset, casts[0][1], parent, specification)
                else:
                    value = ivalue
            elif casts[0][0] == self.CastTypes.STRING:
                # Beginning of the sequence, +1 to adjust for it
                offset_new = self._file_raw.find(b"\x00\x00\x00\x00", offset)
                # Account for 0 size strings
                if offset == offset_new:
                    string = ""
                else:
                    # It's possible that a string ends in \x00 and the next starts
                    # with \x00
                    # UTF-16 must be at least a multiple of 2
                    while (offset_new - offset) % 2:
                        offset_new = self._file_raw.find(b"\x00\x00\x00\x00", offset_new + 1)
                    string = self._file_raw[offset:offset_new].decode("utf-16")
                # Store the offset including the null terminator
                if self.use_dat_value:
                    value = DatValue(string, offset, offset_new - offset + 4, parent, specification)
                else:
                    value = string

            elif casts[0][0] in (self.CastTypes.POINTER_LIST, self.CastTypes.POINTER):
                data = (
                    data
                    if data
                    else struct.unpack(
                        "<" + casts[0][2], self._file_raw[offset : offset + casts[0][1]]
                    )
                )
                data_offset = data[-1] + self.data_offset

                # Instance..
                if self.use_dat_value:
                    dat_value: DatValue = DatValue(
                        data[0] if casts[0][0] == 4 else data,
                        offset,
                        casts[0][1],
                        parent,
                        specification,
                    )
                    value = dat_value
                    if casts[0][0] == self.CastTypes.POINTER_LIST:
                        children: list[DatValue] = []
                        dat_value.children = children
                        for i in range(0, data[0]):
                            child_value = self._cast_from_spec(
                                specification,
                                casts[1:],
                                dat_value,
                                data_offset + i * casts[1:][0][1],
                            )
                            if not isinstance(child_value, DatValue):
                                raise TypeError("List column produced a non-value cell")
                            children.append(child_value)
                    elif casts[0][0] == self.CastTypes.POINTER:
                        child_value = self._cast_from_spec(
                            specification, casts[1:], dat_value, data_offset
                        )
                        if not isinstance(child_value, DatValue):
                            raise TypeError("Pointer column produced a non-value cell")
                        dat_value.child = child_value
                    self.data_parsed.append(value)
                else:
                    if casts[0][0] == self.CastTypes.POINTER_LIST:
                        value = []
                        for i in range(0, data[0]):
                            if casts[1:][0][1] is None:
                                return None
                            else:
                                value.append(
                                    self._cast_from_spec(
                                        specification,
                                        casts[1:],
                                        None,
                                        data_offset + i * casts[1:][0][1],
                                    )
                                )
                    elif casts[0][0] == self.CastTypes.POINTER:
                        value = self._cast_from_spec(specification, casts[1:], None, data_offset)
            # TODO:
            # if parent:
            #    self._data_offset_current = offset
            #    self.data_parsed.append(value)

            return value
        except Exception:
            warnings.warn(f"Failed to cast {casts[0]} at offset {offset} in {self.file_name}")
            raise

    def _process_row(self, rowid):
        offset = 4 + rowid * self.table_record_length
        row_data = self._row_type(self, rowid)
        data_raw = self._file_raw[offset : offset + self.table_record_length]

        # We don't have any data, return early
        if len(data_raw) == 0:
            return row_data

        # Unpacking the entire row in one go will help breaking down the
        # function calls significantly
        row_unpacked = struct.unpack(self.cast_row, data_raw[: self.cast_size])
        i = 0
        for spec, casts in self.cast_spec:
            if casts[0][0] in [3, 6]:
                cell_data = row_unpacked[i : i + 2]
                i += 1
            else:
                cell_data = (row_unpacked[i],)
            row_data.append(self._cast_from_spec(spec, casts, data=cell_data, offset=offset))
            offset += casts[0][1]
            i += 1

        return row_data

    def read(self, raw):
        # TODO: consider memory issues for saving raw contents
        if isinstance(raw, bytes):
            self._file_raw = raw
        elif isinstance(raw, BytesIO):
            self._file_raw = raw.read()
        else:
            raise TypeError("Raw must be bytes or BytesIO instance, got %s" % type)

        # First 4 bytes hold the row count
        self.table_rows = struct.unpack("<I", self._file_raw[0 : self._table_offset])[0]
        # Jump to last byte to get length
        self.file_length = len(self._file_raw)
        separator_offset = DatSeparatorOffset(self._table_offset)
        if self.table_rows:
            while True:
                found = self._file_raw.find(DAT_FILE_MAGIC_NUMBER, separator_offset)
                if found == -1:
                    raise ValueError(f'Did not find data magic number in "{self.file_name}"')
                separator_offset = DatSeparatorOffset(found)
                if (separator_offset - self._table_offset) % self.table_rows == 0:
                    break
                separator_offset = DatSeparatorOffset(separator_offset + 1)
        elif not self._file_raw.startswith(DAT_FILE_MAGIC_NUMBER, separator_offset):
            raise ValueError(f'Did not find data magic number in empty table "{self.file_name}"')

        self.data_offset = separator_offset
        self.table_length = separator_offset - self._table_offset
        self.table_record_length = self.table_length // self.table_rows if self.table_rows else 0

        if self.specification is None:
            self.cast_size = self.table_record_length

        if self.table_rows and self.cast_size > self.table_record_length:
            raise SpecificationError(
                SpecificationError.ERRORS.RUNTIME_ROWSIZE_MISMATCH,
                f'"{self.file_name}": Specification row size {self.cast_size} vs real size {self.table_record_length}',
            )

        self.table_data = []

        # Prepare data section
        self.data_parsed = []

        for i in range(0, self.table_rows):
            self.table_data.append(self._process_row(i))

        if self.auto_build_index:
            self.build_index()

        # The raw file is only needed while rows are parsed. Keeping a
        # second reference to every bundle costs hundreds of MB.
        self._file_raw = b""

        return self.table_data

    def print_data(self):
        """
        For debugging. Prints out data.
        """
        for row in self.table_data:
            print("Row: %s" % row.rowid)
            for k in row.keys():  # noqa: SIM118 - DatRecord iterates values, not keys.
                v = row[k]
                print("|- %s: %s" % (k, v))

    @deprecated
    def export_to_html(self, export_table=True, export_data=False):
        outstr = []
        if export_table:
            outstr.append("<table>")

            outstr.append("<thead>")
            outstr.append("<tr>")
            outstr.append("<th>")
            outstr.append("ROW")
            outstr.append("</th>")
            for key in self.specification["fields"]:
                outstr.append("<th>")
                disp = self.specification["fields"][key]["display"]
                if not disp:
                    disp = key
                outstr.append(disp)
                outstr.append("</th>")
            outstr.append("</tr>")
            outstr.append("</thead>")

            outstr.append("<tbody>")
            for row in self.table_data:
                outstr.append("<tr>")
                outstr.append("<th>")
                outstr.append(str(row.rowid))
                outstr.append("</th>")
                for dv in row:
                    outstr.append("<td>")
                    if self.use_dat_value:
                        outstr.append(str(dv.get_value()))
                    elif isinstance(dv, (DatRecord, IndexResult)):
                        outstr.append(str(dv.rowid))
                    else:
                        outstr.append(str(dv))
                    outstr.append("</td>")
                outstr.append("</tr>")
            outstr.append("</tbody>")

            outstr.append("</table>")
        if export_data:
            outstr.append("<table>")

            outstr.append("<thead>")
            outstr.append("<tr>")
            outstr.append("</tr>")
            outstr.append("</thead>")

            outstr.append("<tbody>")
            outstr.append("</tbody>")

            outstr.append("</table>")
        return "".join(outstr)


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

    def _get_read_args(self, file_name, *args, **kwargs):
        options = super()._get_read_args(file_name, *args, **kwargs)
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

    def _get_file_instance_args(self, file_name, *args, **kwargs):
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
