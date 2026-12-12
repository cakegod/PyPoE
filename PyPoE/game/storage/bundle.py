"""Enums
-------------------------------------------------------------------------------

.. autoclass: ENCODE_TYPES

.. authclass: ENCODE_TYPES_HEX

.. autoclass: PATH_TYPES

Classes
-------------------------------------------------------------------------------

.. autoclass: Bundle

.. autoclass: Index

Index Records
-------------------------------------------------------------------------------

.. autoclass: IndexRecord

.. autoclass: BundleRecord

.. autoclass: FileRecord

.. autoclass: DirectoryRecord
"""

from __future__ import annotations

import os
import struct
from array import array
from bisect import bisect_right
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import cast

import ooz

from PyPoE.game.formats.common import AbstractFileReadOnly, FileSource, ReadBuffer
from PyPoE.support.mixins import ReprMixin
from PyPoE.support.murmur2 import murmur2_64a

__all__ = [
    "ENCODE_TYPES",
    "ENCODE_TYPES_HEX",
    "PATH_TYPES",
    "Bundle",
    "BundleRecord",
    "DirectoryRecord",
    "FileRecord",
    "Index",
    "IndexRecord",
]


class HASH_ALGORITHM(IntEnum):
    FNV1A64 = 1
    MURMURHASH64A = 2


class ENCODE_TYPES_HEX(IntEnum):
    NONE = 0xCC07
    LZHLW = 0x8C00
    LZNIB = 0x8C01
    LZB16 = 0x8C02
    LZBLW = 0x8C03
    LZA = 0x8C04
    LZNA = 0x8C05
    KRAKEN = 0x8C06
    LZH = 0x8C07
    # 8, 9?
    MERMAID = 0x8C0A
    SELKIE = MERMAID
    HYDRA = MERMAID

    BITKNIT = 0x8C0B
    LEVIATHAN = 0x8C0C


class ENCODE_TYPES(IntEnum):
    LZH = 0
    LZHLW = 1
    LZNIB = 2
    NONE = 3
    LZB16 = 4
    LZBLW = 5
    LZA = 6
    LZNA = 7
    KRAKEN = 8
    MERMAID = 9
    BITKNIT = 10
    SELKIE = 11
    HYDRA = 12
    LEVIATHAN = 13


class Bundle(AbstractFileReadOnly[None]):
    def __init__(self) -> None:
        super().__init__()
        self.encoder: ENCODE_TYPES | None = None
        self.unknown: int | None = None
        self.size_decompressed: int | None = None
        self.size_compressed: int | None = None
        self.entry_count: int | None = None
        self.chunk_size: int | None = None
        self.unknown3: int | None = None
        self.unknown4: int | None = None
        self.unknown5: int | None = None
        self.unknown6: int | None = None
        self.chunks: tuple[int, ...] | None = None
        self.data: dict[int, bytes] | bytes = {}
        self._decoded_chunks: set[int] = set()
        self._source: str | None = None
        self._offsets: list[int] = []

    @property
    def is_decompressed(self) -> bool:
        return isinstance(self.data, bytes)

    def _read(self, buffer: ReadBuffer) -> None:
        if self.is_decompressed:
            raise ValueError("Bundle has been decompressed already")

        raw = buffer.read()
        self._read_header(raw, len(raw))
        self._source = None
        self.data = {
            i: raw[start : self._offsets[i + 1]] for i, start in enumerate(self._offsets[:-1])
        }

    def _open_local(self, path: str) -> None:
        # Keep only the chunk table. A patch can reference hundreds of bundles
        # while needing just one or two chunks from each.
        with open(path, "rb") as stream:
            length = os.fstat(stream.fileno()).st_size
            header = stream.read(60)
            (count,) = struct.unpack_from("<I", header, 36)
            if 60 + count * 4 > length:
                raise struct.error("Truncated bundle chunk table")
            self._read_header(header + stream.read(count * 4), length)
        self._source = os.path.abspath(path)
        self.data = {}

    def _read_header(self, raw: bytes, length: int) -> None:
        self.uncompressed_size, self.data_size, self.head_size = struct.unpack_from(
            "<III", raw, offset=0
        )
        offset = 12

        data = struct.unpack_from("<IIQQIIIIII", raw, offset=offset)
        offset += 48

        self.encoder = ENCODE_TYPES(data[0])
        self.unknown = data[1]
        self.size_decompressed = data[2]
        self.size_compressed = data[3]
        self.entry_count = data[4]
        self.chunk_size = data[5]
        self.unknown3 = data[6]
        self.unknown4 = data[7]
        self.unknown5 = data[8]
        self.unknown6 = data[9]

        self.chunks = struct.unpack_from("<%sI" % self.entry_count, raw, offset=offset)
        offset += self.entry_count * 4

        self._offsets = [offset]
        for size in self.chunks:
            offset += size
            self._offsets.append(offset)
        if offset > length:
            raise struct.error("Truncated bundle chunk data")
        self._decoded_chunks.clear()

    def _compressed_chunk(self, index: int) -> bytes:
        if self._source is None:
            raise ValueError("Missing local bundle source")
        start, end = self._offsets[index : index + 2]
        with open(self._source, "rb") as stream:
            stream.seek(start)
            data = stream.read(end - start)
        if len(data) != end - start:
            raise struct.error("Truncated bundle chunk data")
        return data

    def _decode_chunk(self, index: int, chunk_size: int, decoded_size: int) -> bytes:
        chunks = self.data
        if isinstance(chunks, bytes):
            raise ValueError("Bundle has been decompressed already")
        if index not in self._decoded_chunks:
            size = min(chunk_size, decoded_size - index * chunk_size)
            if size <= 0:
                raise ValueError(f"Invalid decoded size for bundle chunk {index}")
            raw = self._compressed_chunk(index) if self._source else chunks[index]
            chunks[index] = bytes(ooz.decompress(raw, size))
            self._decoded_chunks.add(index)
        return chunks[index]

    def extract(self, span: BundleSpan) -> bytes:
        """Extract a file, decoding and caching only the chunks it overlaps."""
        if isinstance(self.data, bytes):
            return span.extract(self.data)
        chunk_size = self.chunk_size
        decoded_size = self.size_decompressed
        if not chunk_size or decoded_size is None:
            raise ValueError("Bundle does not contain a loaded chunk table")
        if span.end > decoded_size:
            raise ValueError("Indexed file extends past the unpacked bundle")
        if span.size == 0:
            return b""
        first, offset = divmod(span.offset, chunk_size)
        last = (span.end - 1) // chunk_size
        chunks = b"".join(
            self._decode_chunk(i, chunk_size, decoded_size) for i in range(first, last + 1)
        )
        return BundleSpan(offset, span.size).extract(chunks)

    def decompress(self, start: int = 0, end: int | None = None) -> bytes:
        """Decode the requested chunks and return the bundle's payload."""
        chunks = self.data
        if isinstance(chunks, bytes):
            return chunks
        chunk_size = self.chunk_size
        decoded_size = self.size_decompressed
        count = len(self._offsets) - 1 if self._source else len(chunks)
        if not count or not chunk_size or decoded_size is None:
            raise ValueError("Bundle does not contain a loaded chunk table")
        if end is None:
            end = count
        for i in range(start, end):
            self._decode_chunk(i, chunk_size, decoded_size)
        payload = b"".join(
            chunks[i] if i in chunks else self._compressed_chunk(i) for i in range(count)
        )
        if len(self._decoded_chunks) == count:
            self.data = payload
            self._decoded_chunks.clear()
        return payload

    @property
    def payload(self) -> bytes:
        data = self.data
        if not isinstance(data, bytes):
            raise ValueError("Bundle has not been decompressed")
        return data


class PATH_TYPES(IntEnum):
    DIR = 1
    FILE = 2


class IndexRecord(ReprMixin):
    SIZE = None


class BundleRecord(IndexRecord):
    """
    Attributes
    ----------
    parent : Index
    name : str
    size : int
    contents : Bundle
    BYTES : int
    """

    __slots__ = ["parent", "name", "size", "contents", "BYTES"]

    _REPR_EXTRA_ATTRIBUTES = dict.fromkeys(__slots__)

    def __init__(self, raw: bytes, parent: Index, offset: int):
        self.parent: Index = parent

        name_length = struct.unpack_from("<I", raw, offset=offset)[0]

        self.name: str = struct.unpack_from("%ss" % name_length, raw, offset=offset + 4)[0].decode()

        self.size: int = struct.unpack_from("<I", raw, offset=offset + 4 + name_length)[0]

        self.BYTES: int = name_length + 8

        self.contents: Bundle | None = None

    @property
    def file_name(self) -> str:
        """
        Returns
        -------
        The full filename of this bundle file
        """
        return self.name + ".bundle.bin"

    @property
    def ggpk_path(self) -> str:
        """
        Returns
        -------
        The path relative to the content.ggpk
        """
        return "Bundles2/" + self.file_name

    def read(self, file_path_or_raw: FileSource, *, decompress: bool = True) -> None:
        """
        Reads the contents of this bundle if they haven't been read already

        Parameters
        ----------
        file_path_or_raw
            see Bundle.read
        decompress
            Decode the whole bundle up front. FileSystem skips this and
            decodes files on demand instead.
        """
        if self.contents is None:
            contents = Bundle()
            if not decompress and isinstance(file_path_or_raw, str):
                contents._open_local(file_path_or_raw)
            else:
                contents.read(file_path_or_raw)
            self.contents = contents
        if decompress:
            self.contents.decompress()


@dataclass(frozen=True, slots=True)
class BundleSpan:
    """A file's byte range within its decompressed bundle."""

    offset: int
    size: int

    @property
    def end(self) -> int:
        return self.offset + self.size

    def extract(self, payload: bytes) -> bytes:
        if self.end > len(payload):
            raise ValueError("Indexed file extends past the unpacked bundle")
        return payload[self.offset : self.end]


class FileRecord(IndexRecord):
    """
    Attributes
    ----------
    parent: Index
    hash: int
    bundle: BundleRecord
    file_offset: int
    file_size: int
    """

    __slots__ = ["parent", "hash", "bundle", "file_offset", "file_size"]

    _REPR_EXTRA_ATTRIBUTES = dict.fromkeys(__slots__)
    SIZE = 20

    def __init__(self, raw: bytes, parent: Index, offset: int):
        data = struct.unpack_from("<QIII", raw, offset=offset)

        self.parent: Index = parent
        self.hash: int = data[0]
        self.bundle: BundleRecord = parent.bundles[data[1]]
        self.file_offset: int = data[2]
        self.file_size: int = data[3]

    @classmethod
    def from_parts(
        cls,
        parent: Index,
        file_hash: int,
        bundle: BundleRecord,
        file_offset: int,
        file_size: int,
    ) -> FileRecord:
        """Build a record from the compact index arrays."""
        record = cls.__new__(cls)
        record.parent = parent
        record.hash = file_hash
        record.bundle = bundle
        record.file_offset = file_offset
        record.file_size = file_size
        return record

    @property
    def span(self) -> BundleSpan:
        return BundleSpan(self.file_offset, self.file_size)

    def get_file(self) -> bytes:
        """
        Returns the file contents associated with this record. For this to work
        the parent's bundle must loaded.

        Returns
        -------
        The contents of the file associated with this record.
        """
        contents = self.bundle.contents
        if contents is None:
            raise ValueError(f"Bundle {self.bundle.file_name!r} is not loaded")
        return contents.extract(self.span)


class DirectoryRecord(IndexRecord):
    """
    Attributes
    ----------
    parent: Index
    hash: int
    offset: int
    size: int
    unknown: int
    """

    __slots__ = ["parent", "hash", "offset", "size", "unknown", "_paths"]

    _REPR_EXTRA_ATTRIBUTES = dict.fromkeys(__slots__)
    SIZE = 20

    def __init__(self, raw: bytes, parent: Index, offset: int):
        self.parent: Index = parent
        data = struct.unpack_from("<QIII", raw, offset=offset)

        self.hash: int = data[0]
        self.offset: int = data[1]
        self.size: int = data[2]
        self.unknown: int = data[3]
        self._paths = None

    def _path_bytes(self) -> list[bytes]:
        if self._paths is None:
            data = self.parent._get_directory_data()
            self._paths = self.parent._make_paths(data[self.offset : self.offset + self.size])
        return self._paths

    @property
    def path(self) -> str:
        """
        Returns
        -------
            The common path of all file paths contained within this directory
        """
        paths = self._path_bytes()
        if paths:
            return paths[0].decode().rsplit("/", maxsplit=1)[0]
        else:
            return ""

    @property
    def paths(self) -> list[str]:
        """
        Returns
        -------
            A list of all files with their full paths (relative to the game
            root) contained within this directory
        """
        return [x.decode() for x in self._path_bytes()]

    @property
    def files(self) -> list[str]:
        """
        Returns
        -------
            A list of files contained in this directory.
        """
        return [x.rsplit(b"/", maxsplit=1)[-1].decode() for x in self._path_bytes()]


def fnv1a_64(data: bytes) -> int:
    """Compute the unsigned 64-bit FNV-1a hash used in older bundle indexes."""
    value = 0xCBF29CE484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return value


def _hash_path_3_21_2(path, seed):
    if isinstance(path, str):
        path = path.encode("utf-8")
    elif not isinstance(path, bytes):
        raise TypeError("path must be a string")
    if path.endswith(b"/"):
        path = path.strip(b"/")
    path = path.lower()
    return murmur2_64a(path, seed)


class FileRecordMap(Mapping[int, FileRecord]):
    """Mapping of file hash to a record built on demand."""

    def __init__(self, parent: Index):
        self.parent = parent

    def __getitem__(self, key: int) -> FileRecord:
        row = self.parent._find_file_row(key)
        if row is None:
            raise KeyError(key)
        return self.parent._file_record(row)

    def __iter__(self) -> Iterator[int]:
        return iter(self.parent._file_hashes)

    def __len__(self) -> int:
        return len(self.parent._file_hashes)


@dataclass(frozen=True, slots=True)
class _FileLookup:
    hashes: array[int]
    rows: array[int]


class Index(Bundle):
    PATH = "Bundles2/_.index.bin"

    def __init__(self, *, sparse_lookup: bool = False) -> None:
        super().__init__()
        self._sparse_lookup = sparse_lookup
        self._sparse_rows: dict[int, int | None] = {}
        self.bundles: dict[int, BundleRecord] = {}
        self.files: FileRecordMap = FileRecordMap(self)
        self.directories: dict[int, DirectoryRecord] = {}
        self._directory_bundle: Bundle | None = None
        self._directory_data: bytes | None = None
        self._file_hashes = array("Q")
        self._file_bundles = array("I")
        self._file_offsets = array("I")
        self._file_sizes = array("I")
        self._file_lookup: _FileLookup | None = None
        self.hash_algorithm: HASH_ALGORITHM | None = None
        self.hash_seed = 0

    def get_dir_record(self, path: str | bytes) -> DirectoryRecord:
        """
        Returns the directory record for the given directory path

        Parameters
        ----------
        path
            Directory path

        Returns
        -------
        DirectoryRecord
            The directory record for the given directory path

        Raises
        ------
        FileNotFoundError
            if the path is not valid
        """
        try:
            return self.directories[self.get_hash(path, type=PATH_TYPES.DIR)]
        except KeyError:
            raise FileNotFoundError() from None

    def get_file_record(self, path: str | bytes) -> FileRecord:
        """
        Returns the file record for the given file path

        Parameters
        ----------
        path
            File path

        Returns
        -------
        FileRecord
            The file record for the given file path

        Raises
        ------
        FileNotFoundError
            if the path is not valid
        """
        row = self._find_file_row(self.get_hash(path, type=PATH_TYPES.FILE))
        if row is None:
            raise FileNotFoundError()
        return self._file_record(row)

    def _get_directory_data(self) -> bytes:
        data = self._directory_data
        if data is None and self._directory_bundle is not None:
            data = self._directory_bundle.decompress()
            self._directory_data = data
            self._directory_bundle = None
        return data if data is not None else b""

    def _read_file_entries(self, raw: bytes, offset: int, count: int) -> None:
        import numpy as np

        dtype = cast(
            "np.dtype[np.void]",
            np.dtype([("hash", "<u8"), ("bundle", "<u4"), ("offset", "<u4"), ("size", "<u4")]),
        )
        entries = np.frombuffer(raw, dtype, count, offset)
        # Copy into native-endian compact arrays so the input index can be released.
        for field, column in (
            ("hash", self._file_hashes),
            ("bundle", self._file_bundles),
            ("offset", self._file_offsets),
            ("size", self._file_sizes),
        ):
            native = entries[field].astype(entries.dtype[field].newbyteorder("="), copy=False)
            column.frombytes(native.tobytes())

    def _build_file_lookup(self) -> None:
        import numpy as np

        # A dense sorted index avoids a second, mostly empty hash table. Stable
        # ordering lets bisect_right select the last record for duplicate hashes.
        hashes = np.frombuffer(self._file_hashes, dtype=np.uint64)
        order = hashes.argsort(kind="stable")
        rows = array("I")
        rows.frombytes(order.astype(np.uint32).tobytes())
        keys = array("Q")
        keys.frombytes(hashes[order].tobytes())
        self._file_lookup = _FileLookup(keys, rows)

    def _find_file_row(self, file_hash: int) -> int | None:
        lookup = self._file_lookup
        if lookup is None:
            if not self._sparse_lookup:
                return None
            if file_hash in self._sparse_rows:
                return self._sparse_rows[file_hash]
            # For a few lookups, scanning native arrays is cheaper than
            # building the full hash table. Switch if the caller needs many.
            if len(self._sparse_rows) >= 128:
                self._build_file_lookup()
                self._sparse_rows.clear()
                return self._find_file_row(file_hash)
            import numpy as np

            matches = np.flatnonzero(np.frombuffer(self._file_hashes, dtype=np.uint64) == file_hash)
            row = int(matches[-1]) if matches.size else None  # Last entry wins, as above.
            self._sparse_rows[file_hash] = row
            return row

        slot = bisect_right(lookup.hashes, file_hash) - 1
        if slot >= 0 and lookup.hashes[slot] == file_hash:
            return lookup.rows[slot]
        return None

    def _file_record(self, row: int) -> FileRecord:
        return FileRecord.from_parts(
            self,
            self._file_hashes[row],
            self.bundles[self._file_bundles[row]],
            self._file_offsets[row],
            self._file_sizes[row],
        )

    def get_hash(self, path: str | bytes, type: PATH_TYPES | None = None) -> int:
        """
        Calculates the 64 bit FNA1a or MurmurHash64A hash value for a given path

        Parameters
        ----------
        path
            path to calculate the hash for
        type
            type of the path (i.e. whether this is a file or directory)

            if not given, it is attempted to infer from the path

        Returns
        -------
        Calculated 64bit hash value
        """
        if self.hash_algorithm == HASH_ALGORITHM.FNV1A64:
            if isinstance(path, str):
                path = path.encode("utf-8")
            elif not isinstance(path, bytes):
                raise TypeError("path must be a string")
            if path.endswith(b"/"):
                if type is None:
                    type = PATH_TYPES.DIR
                path = path.strip(b"/")
            # If type wasn't set before, assume this is a file
            if type == PATH_TYPES.FILE or type is None:
                path = path.lower()
            path += b"++"

            return fnv1a_64(path)
        elif self.hash_algorithm == HASH_ALGORITHM.MURMURHASH64A:
            return _hash_path_3_21_2(path, self.hash_seed)
        raise ValueError("Bundle index does not identify a path hash algorithm")

    def _read(self, buffer: ReadBuffer) -> None:
        if self.bundles:
            raise ValueError("Index bundle has been read already.")
        super()._read(buffer)
        raw = self.decompress()

        bundle_count = struct.unpack_from("<I", raw)[0]
        offset = 4

        for i in range(0, bundle_count):
            br = BundleRecord(raw, self, offset)

            self.bundles[i] = br
            offset += br.BYTES

        file_count = struct.unpack_from("<I", raw, offset=offset)[0]
        offset += 4
        file_end = offset + file_count * FileRecord.SIZE
        if file_end + 4 > len(raw):
            raise struct.error("Truncated bundle index file entries")
        self._read_file_entries(raw, offset, file_count)
        offset = file_end

        count = struct.unpack_from("<I", raw, offset=offset)[0]
        offset += 4
        for _ in range(count):
            dr = DirectoryRecord(raw, self, offset)
            self.directories[dr.hash] = dr
            offset += dr.SIZE

        directory_bundle = Bundle()
        directory_bundle.read(raw[offset:])
        self._directory_bundle = directory_bundle
        self.data = b""
        del raw

        self.hash_algorithm = None
        if len(dirs := self.directories) > 0:
            dir_iter = iter(dirs.values())
            root_entry = next(dir_iter)
            if root_entry.hash == 0x07E47507B4A92E53:
                self.hash_algorithm = HASH_ALGORITHM.FNV1A64
            else:
                h = root_entry.hash
                # Find seed from root directory hash via inverses
                h ^= h >> 47
                h = (h * 0x5F7A0EA7E59B19BD) % 2**64
                h ^= h >> 47
                self.hash_algorithm = HASH_ALGORITHM.MURMURHASH64A
                self.hash_seed = h

        self._sparse_rows.clear()
        if not self._sparse_lookup:
            self._build_file_lookup()

    def _make_paths(self, raw: bytes) -> list[bytes]:
        """

        Parameters
        ----------
        raw
            packed paths

        Returns
        -------
        A list of unpacked paths
        """
        temp = []
        paths = []
        base = False
        offset = 0
        rawlen = len(raw) - 4
        while offset <= rawlen:
            index = struct.unpack_from("<I", raw, offset=offset)[0]
            offset += 4

            if index == 0:
                base = not base
                if base:
                    temp = []
                continue
            else:
                index -= 1

            end_offset = raw.find(b"\x00", offset)
            string = raw[offset:end_offset]
            offset = end_offset + 1

            try:
                string = temp[index] + string
            except IndexError:
                pass  # this is a new string
                pass  # this is a new string

            if base:
                temp.append(string)
            else:
                paths.append(string)

        return paths
