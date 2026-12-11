"""Support for reading .ggpk files.

A .ggpk file, namely content.ggpk, is a container containing a virtual directory
and file contents. It is basically just packing the files together without
compression.

Public API
-------------------------------------------------------------------------------

.. autoclass:: GGPKFile

    .. automethod:: __getitem__

Internal API
-------------------------------------------------------------------------------

General
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
.. autoclass:: DirectoryNode

    .. automethod:: __getitem__

Records
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. autoclass:: GGPKRecord

.. autoclass:: DirectoryRecord

.. autoclass:: FileRecord

.. autoclass:: FreeRecord

Miscellaneous
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. autoclass:: BaseRecord

.. autoclass:: MixinRecord

.. autoclass:: DirectoryRecordEntry

.. autoclass:: GGPKVersion

.. autoclass:: RecordSpan
"""

import io
import os
import struct
import warnings
from dataclasses import dataclass
from enum import IntEnum

from PyPoE.game.formats.common import (
    FILE_SYSTEM_TYPES,
    AbstractFileReadOnly,
    AbstractFileSystemNode,
    FileSource,
    ParserError,
    ReadBuffer,
    WriteBuffer,
)
from PyPoE.support import InheritedDocStringsMeta
from PyPoE.support.decorators import doc
from PyPoE.support.mixins import ReprMixin

__all__ = ["GGPKFile"]

# Errors


class GGPKException(Exception):
    pass


class InvalidTagException(GGPKException):
    pass


class GGPKVersion(IntEnum):
    """Archive version, stored as a 32 bit integer in the :class:`GGPKRecord` header.

    The version only decides how file and directory names are encoded: version
    4 stores them as UTF-32, every other version as UTF-16.
    """

    UTF16 = 2
    UTF32 = 4

    @classmethod
    def _missing_(cls, value: object) -> "GGPKVersion | None":
        # Archives of versions we do not know about must stay readable, so they
        # keep the UTF-16 layout instead of failing on the header.
        if not isinstance(value, int):
            return None
        member = int.__new__(cls, value)
        member._name_ = "V%s" % value
        member._value_ = value
        return member

    @property
    def wchar_encoding(self) -> str:
        """Codec used for file and directory names."""
        return "UTF-32_LE" if self is GGPKVersion.UTF32 else "UTF-16_LE"

    @property
    def wchar_width(self) -> int:
        """Width of a single name character in bytes."""
        return 4 if self is GGPKVersion.UTF32 else 2


@dataclass(frozen=True, slots=True)
class RecordSpan:
    """Byte range a record occupies in the archive.

    Attributes
    ----------
    offset : int
        Starting offset of the record, including its header
    length : int
        Length of the record, including its header
    """

    offset: int
    length: int


def _digest_bytes(digest: int) -> bytes:
    """Return the 32 byte big endian representation of a SHA-256 digest.

    Raises
    ------
    ValueError
        If the digest does not fit into 32 bytes
    """
    if not 0 <= digest < 1 << 256:
        raise ValueError("Hash must be 32 bytes, was %s bytes" % ((digest.bit_length() + 7) // 8))
    return digest.to_bytes(32, "big")


class BaseRecord(ReprMixin):
    """
    Attributes
    ----------
    container : GGPKFile
        Parent GGPKFile
    span : RecordSpan
        Location and length of this record in the archive
    length : int
        Length of the record, including its header
    offset : int
        Starting offset in ggpk
    """

    tag: bytes = b""

    __slots__ = ["_container", "_span"]

    def __init__(self, container: "GGPKFile", span: RecordSpan) -> None:
        self._container = container
        self._span = span

    @property
    def container(self) -> "GGPKFile":
        """The GGPKFile this record belongs to."""
        return self._container

    @property
    def span(self) -> RecordSpan:
        """Location and length of this record in the archive."""
        return self._span

    @property
    def length(self) -> int:
        """Length of the record, including its header."""
        return self._span.length

    @property
    def offset(self) -> int:
        """Starting offset of the record in the archive."""
        return self._span.offset

    def read(self, ggpkfile: ReadBuffer) -> None:
        """
        Read this record's header for the given GGPKFile instance.

        Parameters
        ----------
        ggpkfile : GGPKFile
            GGPKFile instance
        """

    def write(self, ggpkfile: WriteBuffer) -> None:
        """
        Write this record's header for the given GGPKFile instance.

        Parameters
        ----------
        ggpkfile : GGPKFile
            GGPKFile instance
        """
        ggpkfile.write(struct.pack("<I", self.length))
        ggpkfile.write(self.tag)


class MixinRecord:
    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._name = ""
        self._name_length = 0

    @property
    def name(self) -> str:
        """
        Returns and sets the name of the file

        If setting, it also takes care of adjusting name_length accordingly.
        Returns name of the file.

        Returns
        -------
        str
            name of the file
        """
        return self._name

    @name.setter
    def name(self, name: str) -> None:
        self._name = name
        # Account for null bytes
        self._name_length = len(name) + 1


@doc(append=BaseRecord)
class GGPKRecord(BaseRecord):
    """
    The GGPKRecord is the master record of the file; it always contains two
    entries. First is the root directory, 2nd is a FreeRecord.

    Attributes
    ----------
    offsets : list[int]
        List of offsets for records
    """

    tag = b"GGPK"

    __slots__ = [*BaseRecord.__slots__.copy(), "offsets"]

    offsets: list[int]

    @doc(doc=BaseRecord.read)
    def read(self, ggpkfile: ReadBuffer) -> None:
        self._container.version = GGPKVersion(struct.unpack("<i", ggpkfile.read(4))[0])
        self.offsets = [struct.unpack("<q", ggpkfile.read(8))[0] for _i in range(2)]

    @doc(doc=BaseRecord.write)
    def write(self, ggpkfile: WriteBuffer) -> None:
        # Write length & tag
        super().write(ggpkfile)
        ggpkfile.write(struct.pack("<i", int(self._container.version)))
        for offset in self.offsets:
            ggpkfile.write(struct.pack("<q", offset))


class DirectoryRecordEntry(ReprMixin):
    """
    Attributes
    ----------
    hash :  int
        murmur2 32bit hash
    offset :  int
        offset in :class:`GGPKFile`
    """

    def __init__(self, hash: int, offset: int) -> None:
        """
        Parameters
        ----------
        hash :  int
            murmur2 32bit hash
        offset :  int
            offset in GGPKFile
        """
        self.hash: int = hash
        self.offset: int = offset


@doc(append=BaseRecord)
class DirectoryRecord(MixinRecord, BaseRecord):
    """
    Represents a directory in the virtual :class:`GGPKFile` file tree.

    Attributes
    ----------
    _name :  str
        Name of directory
    _name_length :  int
        Length of name
    _entries_length :  int
        Number of directory entries
    hash :  int
        SHA256 hash of file contents
    """

    tag = b"PDIR"

    __slots__ = [
        *BaseRecord.__slots__.copy(),
        "_name",
        "_name_length",
        "entries_length",
        "hash",
        "entries",
    ]

    entries: list[DirectoryRecordEntry]
    entries_length: int
    hash: int

    def __init__(self, container: "GGPKFile", span: RecordSpan) -> None:
        super().__init__(container, span)

    @doc(doc=BaseRecord.read)
    def read(self, ggpkfile: ReadBuffer) -> None:
        self._name_length = struct.unpack("<i", ggpkfile.read(4))[0]
        self.entries_length = struct.unpack("<i", ggpkfile.read(4))[0]
        self.hash = int.from_bytes(ggpkfile.read(32), "big")
        # UTF-16/32 characters
        wchar_width = self._container.wchar_width
        self._name = ggpkfile.read(wchar_width * (self._name_length - 1)).decode(
            self._container.wchar_encoding
        )
        # Null Termination
        ggpkfile.seek(wchar_width, os.SEEK_CUR)
        self.entries = []
        for _i in range(0, self.entries_length):
            self.entries.append(
                DirectoryRecordEntry(
                    hash=struct.unpack("<I", ggpkfile.read(4))[0],
                    offset=struct.unpack("<q", ggpkfile.read(8))[0],
                )
            )

    @doc(doc=BaseRecord.write)
    def write(self, ggpkfile: WriteBuffer) -> None:
        # Error Checking & variable preparation
        hash_bytes = _digest_bytes(self.hash)
        if len(self.entries) != self.entries_length:
            raise ValueError("Numbers of entries must match with length")
        name_str = self._name.encode(self._container.wchar_encoding)
        # Write length & tag
        super().write(ggpkfile)
        ggpkfile.write(struct.pack("<i", self._name_length))
        ggpkfile.write(struct.pack("<i", self.entries_length))
        # Fixed 32-bytes
        ggpkfile.write(hash_bytes)
        ggpkfile.write(name_str)
        ggpkfile.write(b"\x00" * self._container.wchar_width)
        # TODO: len(self.entries)
        for entry in self.entries:
            ggpkfile.write(struct.pack("<I", entry.hash))
            ggpkfile.write(struct.pack("<q", entry.offset))


@doc(append=BaseRecord)
class FileRecord(MixinRecord, BaseRecord):
    """
    Represents a file in the virtual :class:`GGPKFile` file tree.

    Attributes
    ----------
    _name :  str
        Name of file
    _name_length :  int
        Length of name
    hash :  int
        SHA256 hash of file contents
    data_start :  int
        starting offset of data
    data_length :  int
        length of data
    """

    tag = b"FILE"

    __slots__ = [
        *BaseRecord.__slots__.copy(),
        "_name",
        "_name_length",
        "hash",
        "data_start",
        "data_length",
    ]

    hash: int
    data_start: int
    data_length: int

    def __init__(self, container: "GGPKFile", span: RecordSpan) -> None:
        super().__init__(container, span)

    def extract(self, buffer: ReadBuffer | None = None) -> io.BytesIO:
        """
        Extracts this file contents into a memory file object.

        Parameters
        ----------
        buffer : io.Bytes or None
            GGPKFile Buffer to use; if None, open the parent GGPKFile and use
            it as buffer.


        Returns
        -------
        io.BytesIO
            memory file buffer object
        """
        if buffer is None:
            source = self._container._file_path_or_raw
            if source is None:
                raise ValueError("GGPK file must be read before file records can be extracted")
            return self._container.get_read_buffer(source, self.extract)

        # The buffer object is taken care of in get_read_buffer if it's a file
        buffer.seek(self.data_start)
        memfile = io.BytesIO()
        memfile.write(buffer.read(self.data_length))
        # Set the pointer to the beginning
        memfile.seek(0)
        return memfile

    def extract_to(self, directory: str, name: str | None = None) -> None:
        """
        Extracts the file to the given directory.

        Parameters
        ----------
        directory :  str
            the directory to extract the file to
        name : str or None
            the name of the file; if None use the file name as in the record.
        """
        name = self._name if name is None else name
        path = os.path.join(directory, name)
        with open(path, "bw") as exfile:
            # TODO Mem leak?
            exfile.write(self.extract().read())

    @doc(doc=BaseRecord.read)
    def read(self, ggpkfile: ReadBuffer) -> None:
        self._name_length = struct.unpack("<i", ggpkfile.read(4))[0]
        self.hash = int.from_bytes(ggpkfile.read(32), "big")
        # UTF-16/32 characters
        wchar_width = self._container.wchar_width
        self._name = ggpkfile.read(wchar_width * (self._name_length - 1)).decode(
            self._container.wchar_encoding
        )
        # Null Termination
        ggpkfile.seek(wchar_width, os.SEEK_CUR)
        self.data_start = ggpkfile.tell()
        # Length 4B - Tag 4B - STRLen 4B - Hash 32B + STR ?B
        self.data_length = self.length - 44 - self._name_length * wchar_width

        ggpkfile.seek(self.data_length, os.SEEK_CUR)

    @doc(doc=BaseRecord.write)
    def write(self, ggpkfile: WriteBuffer) -> None:
        # Error checking & variable preparation first
        hash_bytes = _digest_bytes(self.hash)

        name_str = self._name.encode(self._container.wchar_encoding)
        # Write length & tag
        super().write(ggpkfile)
        ggpkfile.write(struct.pack("<i", self._name_length))
        # Fixed 32-bytes
        ggpkfile.write(hash_bytes)
        ggpkfile.write(name_str)
        ggpkfile.write(b"\x00" * self._container.wchar_width)

        # TODO: Write File Contents here?


@doc(append=BaseRecord)
class FreeRecord(BaseRecord):
    """
    Attributes
    ----------
    next_free : int
        offset of next :class:`FreeRecord`
    """

    tag = b"FREE"

    __slots__ = [*BaseRecord.__slots__.copy(), "next_free"]

    next_free: int

    @doc(doc=BaseRecord.read)
    def read(self, ggpkfile: ReadBuffer) -> None:
        self.next_free = struct.unpack("<q", ggpkfile.read(8))[0]
        ggpkfile.seek(self.length - 16, os.SEEK_CUR)

    @doc(doc=BaseRecord.write)
    def write(self, ggpkfile: WriteBuffer) -> None:
        # Write length & tag
        super().write(ggpkfile)
        ggpkfile.write(struct.pack("<q", self.next_free))


class DirectoryNode(AbstractFileSystemNode):
    """
    Attributes
    ----------
    children : dict[str, DirectoryNode]
        list of parent :class:`DirectoryNode` instances (i.e. files and
        directories)
    parent : DirectoryNode
        parent :class:`DirectoryNode` or None if this is the root node
    record : :class:`DirectoryRecord` or :class:`FileRecord`
        associated record
    hash : int or None
        some kind of hash the game uses
    """

    __slots__ = ["record", "hash", *AbstractFileSystemNode.__slots__]

    _REPR_ARGUMENTS_IGNORE = {"parent"}

    def __init__(
        self,
        parent: "DirectoryNode | None",
        is_file: bool,
        record: DirectoryRecord | FileRecord,
        hash: int | None,
    ) -> None:
        super().__init__(parent=parent, is_file=is_file, file_system_type=FILE_SYSTEM_TYPES.GGPK)
        self.record: DirectoryRecord | FileRecord = record
        self.hash: int | None = hash

    def __getitem__(self, item: str) -> "DirectoryNode":
        node = super().__getitem__(item)
        if not isinstance(node, DirectoryNode):
            raise FileNotFoundError("%s/%s is not a GGPK directory node" % (self.get_path(), item))
        return node

    @property
    def name(self) -> str:
        return self.record.name

    @property
    def data(self) -> bytes:
        if not self.is_file:
            raise ValueError("Only files can have their data extracted")
        record = self.record
        if not isinstance(record, FileRecord):
            raise ValueError("Only file records can have their data extracted")
        return record.extract().read()


class GGPKFile(AbstractFileReadOnly[None], metaclass=InheritedDocStringsMeta):
    """
    Representation of a .ggpk file.

    Attributes
    ----------
    directory : DirectoryNode
        root :class:`DirectoryNode` instance
    records : dict[int, BaseRecord]
        mapping of offset -> record instances
    version : GGPKVersion
        archive version, as stored in the :class:`GGPKRecord` header
    """

    EXTENSION = ".ggpk"

    def __init__(self, *args: object, **kwargs: object) -> None:
        AbstractFileReadOnly.__init__(self, *args, **kwargs)
        self.version: GGPKVersion = GGPKVersion.UTF16
        self.directory: DirectoryNode | None = None
        self.records: dict[int, BaseRecord] = {}
        self._file_path_or_raw: FileSource | None = None

    def __getitem__(self, item: str) -> DirectoryNode:
        """
        Returns the specified node for the specified file path

        Parameters
        ----------
        item
            file path

        Returns
        -------
            the :class:`DirectoryNode` instance if found

        Raises
        ------
        ValueError
            if directory is not build
        FileNotFoundError
            if file was not found

        See Also
        --------
        DirectoryNode.__getitem__
        """
        if self.directory is None:
            raise ValueError("Directory not build")
        if item == "ROOT":
            return self.directory

        return self.directory[item]

    #
    # Properties
    #

    def _is_parsed(self) -> bool:
        """
        Whether the directory has been built.
        """
        return self.directory is not None

    is_parsed = property(fget=_is_parsed)

    @property
    def wchar_encoding(self) -> str:
        return self.version.wchar_encoding

    @property
    def wchar_width(self) -> int:
        return self.version.wchar_width

    #
    # Private
    #

    def _read_record(
        self, records: dict[int, BaseRecord], ggpkfile: ReadBuffer, offset: int
    ) -> None:
        length = struct.unpack("<I", ggpkfile.read(4))[0]
        tag = ggpkfile.read(4)
        span = RecordSpan(offset=offset, length=length)

        if tag == b"FILE":
            record: BaseRecord = FileRecord(self, span)
        elif tag == b"FREE":
            record = FreeRecord(self, span)
        elif tag == b"PDIR":
            record = DirectoryRecord(self, span)
        elif tag == b"GGPK":
            record = GGPKRecord(self, span)
        else:
            raise InvalidTagException(tag)

        record.read(ggpkfile)
        records[offset] = record

    def diff(
        self, other_ggpk: "GGPKFile", out_file: str | None = None
    ) -> tuple[list[str], list[str], list[str]]:
        """
        Creates a list of file paths that differ between this GGPKFile instance
        and another GGPKFile instance.
        This will take into account new, deleted and changed files.

        Optionally writes this list to the specified out_file

        Parameters
        ----------
        other_ggpk : GGPKFile
            Other parsed GGPKFile instance to compare against
        out_file : str or None
            File to optionally write the output to.

        Returns
        -------
        list[str]
            List of new file paths
        list[str]
            List of deleted file paths
        list[str]
            List of changed file paths (different hash)

        Raises
        ------
        TypeError
            if other_ggpk is not a GGPKFile instance
        ValueError
            if any of the GGPKFile instances are not parsed
        ValueError
            if any of the GGPKFile instances do not have their directory build
        """
        if not isinstance(other_ggpk, GGPKFile):
            raise TypeError("other_ggpk must a parsed GGPK file instance")

        directory = self.directory
        other_directory = other_ggpk.directory
        if directory is None or other_directory is None:
            raise ValueError("Both ggpk files must be parsed and have their directory build.")

        first_files = _file_hashes(directory)
        second_files = _file_hashes(other_directory)

        new_files = sorted(first_files.keys() - second_files.keys())
        deleted_files = sorted(second_files.keys() - first_files.keys())
        changed_files = [
            file_path
            for file_path in sorted(first_files.keys() | second_files.keys())
            if file_path in first_files
            and file_path in second_files
            and first_files[file_path] != second_files[file_path]
        ]

        if out_file:
            with open(out_file, "w") as f:
                f.write("Diff between two ggpk files\n")
                f.write("\n")

                for header, k in (
                    ("New files", new_files),
                    ("Removed files", deleted_files),
                    ("Changed files", changed_files),
                ):
                    f.write("\n")
                    f.write("=" * 80)
                    f.write("\n")
                    f.write(header)
                    f.write("\n\n")
                    for fn in k:
                        f.write(fn)
                        f.write("\n")

        return new_files, deleted_files, changed_files

    def build_directory(self, parent: DirectoryNode | None = None) -> DirectoryNode:
        """
        Rebuilds the directory or the specified :class:`DirectoryNode`
        If the root directory is rebuild it will be stored in the directory
        object variable.

        Parameters
        ----------
        parent : :class:`DirectoryNode` or None
            parent :class:`DirectoryNode`. If None generate the root directory


        Returns
        -------
        DirectoryNode
            Returns the parent node or the root node if parent was None


        Raises
        ------
        ParserError
            if performed without calling .read() first
            if offsets pointing to records types which are not
            :class:`FileRecord` or :class:`DirectoryRecord`
        """
        if not self.records:
            raise ParserError("No records - perform .read() first")

        # Build Root directory
        if parent is None:
            master = self.records[0]
            if not isinstance(master, GGPKRecord):
                raise ParserError("First record is not a GGPKRecord, got %s" % type(master))

            root_record: DirectoryRecord | None = None
            for offset in master.offsets:
                record = self.records[offset]
                if isinstance(record, DirectoryRecord):
                    root_record = record
                    break
            if root_record is None:
                raise ParserError("GGPKRecord does not contain a DirectoryRecord")

            root = DirectoryNode(
                parent=None,
                is_file=False,
                record=root_record,
                hash=None,
            )

            self.directory = root
        else:
            root = parent

        pending: list[tuple[int, int, DirectoryNode]] = [
            (entry.offset, entry.hash, root) for entry in _directory_record(root).entries
        ]

        try:
            while True:
                offset, entry_hash, target = pending.pop()
                record = self.records.get(offset)
                if record is None:
                    continue
                if isinstance(record, DirectoryRecord):
                    node = DirectoryNode(
                        parent=target,
                        is_file=False,
                        record=record,
                        hash=entry_hash,
                    )
                    target.children[record.name] = node
                    for entry in record.entries:
                        pending.append((entry.offset, entry.hash, node))
                elif isinstance(record, FileRecord):
                    target.children[record.name] = DirectoryNode(
                        parent=target,
                        is_file=True,
                        record=record,
                        hash=entry_hash,
                    )
                else:
                    raise ParserError(
                        "Directory entry does not point to a file or directory record,"
                        " got %s" % type(record)
                    )
        except IndexError:
            pass

        return root

    directory_build = build_directory

    def _read(self, buffer: ReadBuffer) -> None:
        """
        Reads the records from the file into object.records.
        """
        records: dict[int, BaseRecord] = {}
        offset = 0
        size = buffer.seek(0, os.SEEK_END)

        # Reset Pointer
        buffer.seek(0, os.SEEK_SET)

        while offset < size:
            try:
                self._read_record(
                    records=records,
                    ggpkfile=buffer,
                    offset=offset,
                )
            except InvalidTagException as e:
                warnings.warn("Invalid tag %s - seeking next valid tag" % e.args)
                buffer.seek(offset)

                not_found = True
                # Offset by 3 so I can capture things in the middle of chunks
                offset -= 3
                while not_found:
                    chunk = buffer.read(4096)
                    # TODO: Maybe remove free and GGPK here for speedups
                    for bytestr in (b"FILE", b"PDIR", b"FREE", b"GGPK"):
                        index = chunk.find(bytestr)
                        if index == -1:
                            continue
                        else:
                            # The tag is preceeded by u32 length
                            offset = buffer.tell() - 4096 + index - 4
                            buffer.seek(offset)
                            not_found = False
                            break
                    else:
                        # Offset by 3 again to account for the size of 4
                        offset += 4093
                        buffer.seek(offset)
                        if len(chunk) < 4096:
                            break
            else:
                offset = buffer.tell()
        self.records = records

    @doc(prepend=AbstractFileReadOnly.read)
    def read(self, file_path_or_raw: FileSource, *args: object, **kwargs: object) -> None:
        super().read(file_path_or_raw, *args, **kwargs)
        self._file_path_or_raw = file_path_or_raw


def _directory_record(node: DirectoryNode) -> DirectoryRecord:
    """Return the directory record of the given node.

    Raises
    ------
    ParserError
        If the node does not reference a directory record
    """
    record = node.record
    if not isinstance(record, DirectoryRecord):
        raise ParserError("%s is not a directory record" % node.get_path())
    return record


def _file_hashes(directory: DirectoryNode) -> dict[str, int]:
    """Collect the content hash of every file below the given directory."""
    hashes: dict[str, int] = {}

    def add_file(node: DirectoryNode, depth: int) -> None:
        record = node.record
        if isinstance(record, FileRecord):
            hashes[node.get_path()] = record.hash

    directory.walk(add_file)
    return hashes
