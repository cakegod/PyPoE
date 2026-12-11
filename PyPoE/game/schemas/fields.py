"""Data fields to be used in the specifications

About .dat files.
-------------------------------------------------------------------------------

.dat files are basically a binary database. They have a fixed width data
section and a variable width data section.

The header of the file contains the number of rows and the size of the rows,
so we can determine with certainty how large it would be. Together this is
fixed size data section.

The variable size section starts with a magic keyword 0xBBbbBBbbBBbbBB and
then is just filled with the data (which can not be read properly without
understanding the fixed width section - all data is referenced).

Note that some of the .dat files have been purposefully stripped of their
rows and data so they can not be read.

Style Guide
-------------------------------------------------------------------------------

Fields should be named with a proper name. CamelCase should be used on the all
the keys.

Related values should be have a prefix which is separated by a underscore.
For example, if there are two columns one of which provides a list of Ids and
the other provides a list of Values, you'd do something like:

* MyValue_Ids
* MyValue_Values

If it is unknown what the field does, name it after the datatype and replace N:
    Index<N>
        for unknown strings (ref|string)
    Unknown<N>
        for unknown values (byte, short, int, long & unsigned variants)
    Data<N>
        for unknown data (ref|list)
    Flag<N>
        for unknown boolean values (bool)
    Key<N>
        for unknown keys (likely to be a key, ulong type)

If it is known what the field does
    <WhatAmI>
        Use a good name. For example ItemLevel if the key is item level
    <OtherDat>Key
        If you know this field references another dat file use this naming;
        for example WorldAreasKey
    <OtherDat>Keys
        Similar to above, but use this for a list of keys
    <EXT>File
        Use this for a ref|string that contains a file path
        Replace <EXT> with the extension of the file, for example:
        DDSFile for a file with the .dds extension
    Id
        Use this for primary key value. Usually also the first value in a row

Editing guide
-------------------------------------------------------------------------------

New file:
Use int or uint types if you have a new .dat and fill it up until the data
size (pad with short/byte if necessary).

Finding out the proper type:

- an int field followed by a all 0 field is usually an ulong reference key

  - this also applies to lists, i.e. a ref|list|uint with each entry followed
    by a zero is probably a ref|list|ulong instead (and a key).

- an int field with ever increasing numbers not larger then data section is
  a pointer to the data section. If preceeded by a value > 0, it may be a
  list; otherwise it may be a string

  - if the value is increasing but out of bounds, the int may be at the wrong
    position, i.e. preceeded by byte(s) or short.

- list and strings may be empty

  - multiple empty lists may point at the same position in the data
  - empty strings will still take up 4 bytes of space (the zero terminator)

- if you see there are gaps or overlapping values in data section, considering
  increasing/decreasing the type accordingly (i.e. from ref|uint to ref|ulong)

  - if that doesn't help, the key might not be a reference

Finding out the proper meaning:

- First of all, mind the game! A lot can be deducted from knowing the game
  well.
- Keep the name of the file in mind;

  - it's common for files to have references to other related files (i.e. a
    xxxMasterMission is most likely to contain a reference to Master.dat
    somewhere)
  - the values will usually relate the file name obviously; i.e. will contain
    stats/mods for the items, their visuals, and so on

    - often these are supplied as keys (or Key1, Key2, Value1, Value2 ...)

- Look at the minimum and maximum of the values; often they only have a
  specific range which can hint at their meaning

  - 0 to 100 can often be Level related
  - Values with a base line of 1000 (or more rarely 100) above 0 are often
    spawn chance or weighting related.

- Values often appear as pairs, for example:

  - Spawn Weight

    - ref|list|ulong -> Tags.dat keys
    - ref|list|int -> Values

  - Stats

   - ulong -> Stat key
   - int -> Value (sometimes 2x for min/max rollable range)


Regarding references/keys to other files:

- Generally for their type:

  - ulong if referencing another file
  - uint if referencing the same file
  - None (0xFEFEFEFE) is a pretty solid giveaway

- Offsets:

  - Usually the other dat file, starting at 0 (offset not needed, default)
  - If the file has been blanked or if it referencing a specific column,
    often it uses offset 1

- Finding out what they reference to:

  - if the keys is very small it's likely to refer to a file with little
    entries (like difficulty, master, etc), like wise for big keys.
  - based on what the file does related files can often be deducted
  - references to Tags.dat and Mods.dat are very common

- if possible, test the references out and see if they make sense

Lastly, I suppose you could also try to reverse engineer the PathOfExile.exe
and see whether you find any structs for the files.

Documentation
===============================================================================

.. autoclass:: Specification

.. autoclass:: TableSpec

.. autoclass:: Field

.. autoclass:: VirtualField
"""

from collections import OrderedDict
from collections.abc import Iterable, Mapping, Sequence
from enum import StrEnum
from types import ModuleType
from typing import ClassVar, Literal, TypeAlias, overload

from PyPoE.game import constants
from PyPoE.game.schemas.errors import SpecificationError
from PyPoE.support.mixins import ReprMixin

__all__ = [
    "Field",
    "FieldKey",
    "FieldKind",
    "FieldName",
    "FieldType",
    "Specification",
    "TableName",
    "TableSpec",
    "VirtualField",
    "is_list_field_type",
]

FieldType: TypeAlias = str
"""Type of a field; see the type syntax in :class:`Field`.

Examples are ``"ulong"``, ``"ref|string"`` or ``"ref|list|uint"``.
"""

FieldName: TypeAlias = str
"""Name of a column, either of the field itself or of the referenced column."""

TableName: TypeAlias = str
"""Name of a table in the specification, e.g. ``"WorldAreas.dat"``."""

FieldKey: TypeAlias = TableName
"""Table referenced by a foreign key field, e.g. ``"WorldAreas.dat"``."""


class FieldKind(StrEnum):
    """Individual tokens a :data:`FieldType` string is made of."""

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


class _Common:
    """Behaviour shared by :class:`Field` and :class:`VirtualField`."""

    __slots__: ClassVar[tuple[str, ...]]

    def as_dict(self) -> dict[str, object]:
        """
        Returns
        -------
        dict
            Returns itself as dictionary without any class references
        """
        return {k: getattr(self, k) for k in self.__slots__}


class Specification(dict[FieldKey, "TableSpec"]):
    """
    Specification file
    """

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
        """
        Performs validation on the current data in the specification

        Raises
        ------
        SpecificationError
            Raised when any errors occur.

            See :py:mod:`PyPoE.game.schemas.errors` for details
            on errors and error codes.

        """
        for file_name, file in self.items():
            for field_name, field in file.fields.items():
                # Validation
                if field.key:
                    if field.key not in self:
                        raise SpecificationError(
                            SpecificationError.ERRORS.INVALID_FOREIGN_KEY_FILE,
                            "%(dat_file)s->%(field)s->key: %(other)s is not in specification"
                            % {
                                "dat_file": file_name,
                                "field": field_name,
                                "other": field.key,
                            },
                        )

                    other_key = field.key_id
                    if other_key and other_key not in self[field.key].fields:
                        raise SpecificationError(
                            SpecificationError.ERRORS.INVALID_FOREIGN_KEY_ID,
                            "%(dat_file)s->%(field)s->key_id: %(other)s->"
                            "%(other_key)s not in specification"
                            % {
                                "dat_file": file_name,
                                "field": field_name,
                                "other": field.key,
                                "other_key": other_key,
                            },
                        )

                if field.enum:
                    if field.key:
                        raise SpecificationError(
                            SpecificationError.ERRORS.INVALID_ARGUMENT_COMBINATION,
                            "%(dat_file)s->%(field)s->enum: Either key or enum can "
                            "be specified but never both."
                            % {
                                "dat_file": file_name,
                                "field": field_name,
                            },
                        )
                    if not hasattr(self.constants, field.enum):
                        raise SpecificationError(
                            SpecificationError.ERRORS.INVALID_ENUM_NAME,
                            "%(dat_file)s->%(field)s->enum: Invalid constant enum "
                            '""%(enum)s" specified'
                            % {
                                "dat_file": file_name,
                                "field": field_name,
                                "enum": field.enum,
                            },
                        )

            for field_name, virtual_field in file.virtual_fields.items():
                # Validation
                if field_name in file.fields:
                    raise SpecificationError(
                        SpecificationError.ERRORS.VIRTUAL_KEY_DUPLICATE,
                        "%(dat_file)s->virtual_fields->%(field)s use the same name "
                        "as a key specified in %(dat_file)s->fields"
                        % {
                            "dat_file": file_name,
                            "field": field_name,
                        },
                    )

                if not virtual_field.fields:
                    raise SpecificationError(
                        SpecificationError.ERRORS.VIRTUAL_KEY_EMPTY,
                        "%(dat_file)s->virtual_fields->%(field)s->fields is empty"
                        % {
                            "dat_file": file_name,
                            "field": field_name,
                        },
                    )

                for other_field in virtual_field.fields:
                    if other_field not in file.fields and other_field not in file.virtual_fields:
                        raise SpecificationError(
                            SpecificationError.ERRORS.VIRTUAL_KEY_INVALID_KEY,
                            "%(dat_file)s->virtual_fields->%(field)s->fields: "
                            'Field "%(other_field)s" does not exist'
                            % {
                                "dat_file": file_name,
                                "field": field_name,
                                "other_field": other_field,
                            },
                        )
                    if (
                        virtual_field.zip
                        and other_field in file.fields
                        and not is_list_field_type(file.fields[other_field].type)
                    ):
                        raise SpecificationError(
                            SpecificationError.ERRORS.VIRTUAL_KEY_INVALID_DATA_TYPE,
                            "%(dat_file)s->virtual_fields->%(field)s->zip: The zip "
                            'option requires "%(other_field)s" to be a list'
                            % {
                                "dat_file": file_name,
                                "field": field_name,
                                "other_field": other_field,
                            },
                        )

    def as_dict(self) -> dict[FieldKey, dict[str, object]]:
        """
        Returns
        -------
        dict
            Returns itself as dictionary without any class references
        """
        return {k: v.as_dict() for k, v in self.items()}


class TableSpec:
    """
    Represents the schema of one table in the specification.

    Parameters
    ----------
    fields : OrderedDict
        OrderedDict containing the field name as key and a :class:`Field`
        instance as value
    virtual_fields : OrderedDict
        OrderedDict containing the field name as key and a
        :class:`VirtualField` instance as value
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
    """

    __slots__: ClassVar[tuple[str, ...]] = (
        "fields",
        "virtual_fields",
        "columns",
        "columns_all",
        "columns_data",
        "columns_unique",
        "columns_zip",
    )

    fields: OrderedDict[FieldName, "Field"]
    virtual_fields: OrderedDict[str, "VirtualField"]
    columns: OrderedDict[FieldName, None]
    columns_all: OrderedDict[FieldName, None]
    columns_data: OrderedDict[FieldName, None]
    columns_unique: OrderedDict[FieldName, None]
    columns_zip: OrderedDict[FieldName, None]

    def __init__(
        self,
        fields: Sequence["Field"] | None = None,
        virtual_fields: Sequence["VirtualField"] | None = None,
    ) -> None:
        """
        Parameters
        ----------
        fields
            OrderedDict containing the field name as key and a :class:`Field`
            instance as value
        virtual_fields
            OrderedDict containing the field name as key and a
            :class:`VirtualField` instance as value
        """
        self.fields = OrderedDict()
        for field in fields or ():
            name = field.name
            if name is None:
                raise ValueError("Every field in a file definition must have a name.")
            if name in self.fields:
                raise ValueError("Field names must be unique within each file definition.")
            self.fields[name] = field

        if virtual_fields is None:
            self.virtual_fields = OrderedDict()
        else:
            self.virtual_fields = OrderedDict((field.name, field) for field in virtual_fields)

        # Set utility columns from the given data
        self.columns = OrderedDict()
        self.columns_unique = OrderedDict()

        for field_name, field in self.fields.items():
            self.columns[field_name] = None
            if field.unique:
                self.columns_unique[field_name] = None

        self.columns_all = OrderedDict(self.columns)
        self.columns_data = OrderedDict(self.columns)
        self.columns_zip = OrderedDict(self.columns)

        if self.virtual_fields:
            delete = set()
            delete_zip = set()

            for field_name, virtual_field in self.virtual_fields.items():
                self.columns[field_name] = None
                self.columns_all[field_name] = None
                self.columns_zip[field_name] = None
                if virtual_field.zip:
                    delete_zip.update(virtual_field.fields)

                delete.update(virtual_field.fields)

            for item in delete:
                try:
                    del self.columns[item]
                # TODO: This can happen when virtual keys are invalid, move from validator to here?
                except KeyError:
                    pass

            for item in delete_zip:
                if item in self.columns_zip:
                    del self.columns_zip[item]

    @overload
    def __getitem__(self, item: Literal["fields"]) -> OrderedDict[FieldName, "Field"]: ...

    @overload
    def __getitem__(self, item: Literal["virtual_fields"]) -> OrderedDict[str, "VirtualField"]: ...

    @overload
    def __getitem__(
        self,
        item: Literal["columns", "columns_all", "columns_data", "columns_unique", "columns_zip"],
    ) -> OrderedDict[FieldName, None]: ...

    @overload
    def __getitem__(self, item: str) -> object: ...

    def __getitem__(self, item: str) -> object:
        return getattr(self, item)

    def as_dict(self) -> dict[str, object]:
        """
        Returns
        -------
        dict
            Returns itself as dictionary without any class references
        """
        out: dict[str, object] = {}
        for k in self.__slots__:
            if k == "fields":
                out[k] = OrderedDict([(ok, ov.as_dict()) for ok, ov in self.fields.items()])
            elif k == "virtual_fields":
                out[k] = OrderedDict([(ok, ov.as_dict()) for ok, ov in self.virtual_fields.items()])
            else:
                out[k] = getattr(self, k)
        return out


class Field(_Common, ReprMixin):
    """
    Fields instances are used to tie a specific set of information to a
    column field.

    **Type Syntax**

    I've mostly adapted the Syntax from VisualGGPK2, but it may be subject to
    change to the python struct data types; for now they'll stay since bool is
    most certainly more readable then ?.

    Base types:
        bool
            8 bit integer value, first bit is 1 or 0 (cocered to True/False)
        byte
            8 bit integer value, signed
        ubyte
            8 bit integer value, unsigned
        short
            16 bit integer value, signed
        ushort
            16 bit integer value, unsigned
        int
            32 bit integer value, signed
        uint
            32 bit integer value, unsigned
        long
            64 bit integer value, signed
        ulong
            64 bit integer value, unsigned
        float
            32 bit floating point value, single precision
        double
            64 bit floating point value, double precision

    Variable/Pointer types:
        ref|<other>
            32 or 64 bit value, unsigned

            a pointer to the data section
        ref|list|<other>
            two 32 bit values, unsigned

            first value determines the size of the list

            second value is the pointer to the data section
        ref|string
            just like a normal reference, but it will parse as null terminated
            utf16_le encoded string

    """

    __slots__: ClassVar[tuple[str, ...]] = (
        "type",
        "key",
        "key_id",
        "key_offset",
        "enum",
        "unique",
        "file_path",
        "file_ext",
        "display",
        "display_type",
        "description",
    )
    # ``name`` is deliberately not a slot: it is not part of as_dict() output.

    type: FieldType
    key: FieldKey | None
    key_id: FieldName | None
    key_offset: int
    enum: str | None
    unique: bool
    file_path: bool
    file_ext: str | None
    display: str | None
    display_type: str
    description: str | None
    name: FieldName | None

    def __init__(
        self,
        type: FieldType,
        key: FieldKey | None = None,
        key_id: FieldName | None = None,
        key_offset: int = 0,
        enum: str | None = None,
        unique: bool = False,
        file_path: bool = False,
        file_ext: str | None = None,
        display: str | None = None,
        display_type: str | None = None,
        description: str | None = None,
        name: FieldName | None = None,
    ) -> None:
        """
        All parameters except type are optional.

        Parameters
        ----------
        type
            Required. The type. See Type Syntax above
        key
            Name of the .dat file that is reference. Must exist in the
            specification.
        key_id
            Name of the column in the other dat file that is referenced.

            This should be specified together with key, alone it does nothing.

            If the column is indexed (i.e. unique), this is fast.
        key_offset
            Offset at which the key of the other file starts.
            This generally useful when it's a key_id value, but the keys are
            numbered rowid+1 for example (so offset would be 1).

            This should be specified together with key, alone it does nothing.
        enum
            Enum from :py:mod:`PyPoE.game.constants` to use for this field
        unique
            Whether each value contained in this file is unique.
        file_path
            Whether the entry is a file path. Please note this should also be
            set if there is no file extension.
        file_ext
            The extension of the file, if any.

            Most of the time this should be set together with file_path, unless
            there is no path given.
        display
            String to show instead of the field id when displaying this
        display_type
            Python formatter syntax for outputting the value
        description
            Description of what this field does
        name
            Name of the field
        """
        self.type = type
        self.key = key
        self.key_id = key_id
        self.key_offset = key_offset
        self.enum = enum
        self.unique = unique
        self.file_path = file_path
        self.file_ext = file_ext
        self.display = display
        self.description = description
        self.name = name

        if display_type is None:
            self.display_type = "{0:.6f}" if type == FieldKind.FLOAT else "{0}"
        else:
            self.display_type = display_type

    @overload
    def __getitem__(self, item: Literal["type", "display_type"]) -> str: ...

    @overload
    def __getitem__(
        self,
        item: Literal["key", "key_id", "enum", "file_ext", "display", "description", "name"],
    ) -> str | None: ...

    @overload
    def __getitem__(self, item: Literal["key_offset"]) -> int: ...

    @overload
    def __getitem__(self, item: Literal["unique", "file_path"]) -> bool: ...

    @overload
    def __getitem__(self, item: str) -> object: ...

    def __getitem__(self, item: str) -> object:
        return getattr(self, item)


class VirtualField(_Common, ReprMixin):
    """
    Virtual fields are based off other Field instances and provide additional
    convenience options such as grouping certain fields together.
    """

    __slots__: ClassVar[tuple[str, ...]] = ("name", "fields", "zip", "alias")

    name: str
    fields: tuple[str, ...]
    zip: bool
    alias: bool

    def __init__(
        self, name: str, fields: Sequence[str], zip: bool = False, alias: bool = False
    ) -> None:
        """

        Parameters
        ----------
        name

        fields
            List of fields to coerce into one field.
            All fields must be exist, but they can be either a regular or
            virtual field or combination of.
        zip
             Whether to zip the fields together.
             This option requires each of the referenced fields to be a list.
        alias
             Returns the first non-null field value instead of a list of all values.
        """
        self.name = name
        self.fields = tuple(fields)
        self.zip = zip
        self.alias = alias

    @overload
    def __getitem__(self, item: Literal["name"]) -> str: ...

    @overload
    def __getitem__(self, item: Literal["fields"]) -> tuple[str, ...]: ...

    @overload
    def __getitem__(self, item: Literal["zip", "alias"]) -> bool: ...

    @overload
    def __getitem__(self, item: str) -> object: ...

    def __getitem__(self, item: str) -> object:
        return getattr(self, item)


class Alias(VirtualField):
    """Virtual field that resolves to the first non-null value of a single field."""

    def __init__(self, name: str, target: str) -> None:
        super().__init__(name, (target,), alias=True)


class Zip(VirtualField):
    """Virtual field that zips the values of multiple list fields together."""

    def __init__(self, name: str, fields: Sequence[str]) -> None:
        super().__init__(name, fields, zip=True)
