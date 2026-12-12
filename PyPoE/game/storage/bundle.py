"""Read the game's chunked bundles and look up files in their packed index."""

from __future__ import annotations

import os
import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property
from io import BytesIO

import numpy as np
import ooz
from numpy.typing import NDArray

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

        self._source = None
        self.data = dict(enumerate(self._chunks(buffer)))

    def _chunks(self, buffer: ReadBuffer, length: int | None = None) -> Iterator[bytes]:
        self._read_header(buffer, length)
        for size in self.chunks or ():
            chunk = buffer.read(size)
            if len(chunk) != size:
                raise struct.error("Truncated bundle chunk data")
            yield chunk

    def verify_file(self, path: str) -> int:
        """Check every compressed chunk without keeping the decoded payload."""
        with open(path, "rb") as stream:
            chunks = self._chunks(stream, os.fstat(stream.fileno()).st_size)
            size = sum(len(self._unpack(i, raw)) for i, raw in enumerate(chunks))
        if not size or size != self.size_decompressed:
            raise ValueError(f"Expected {self.size_decompressed} decoded bytes, got {size}")
        return size

    def _open_local(self, path: str) -> None:
        # Keep only the chunk table until the first file is requested.
        with open(path, "rb") as stream:
            self._read_header(stream, os.fstat(stream.fileno()).st_size)
        self._source = os.path.abspath(path)
        self.data = {}

    def _read_header(self, buffer: ReadBuffer, length: int | None = None) -> None:
        (
            self.uncompressed_size,
            self.data_size,
            self.head_size,
            encoder,
            self.unknown,
            self.size_decompressed,
            self.size_compressed,
            self.entry_count,
            self.chunk_size,
            self.unknown3,
            self.unknown4,
            self.unknown5,
            self.unknown6,
        ) = struct.unpack("<IIIIIQQIIIIII", buffer.read(60))
        self.encoder = ENCODE_TYPES(encoder)
        size = 4 * self.entry_count
        offset = 60 + size
        if length is not None and offset > length:
            raise struct.error("Truncated bundle chunk table")
        self.chunks = struct.unpack(f"<{self.entry_count}I", buffer.read(size))
        self._offsets = [offset]
        for size in self.chunks:
            offset += size
            self._offsets.append(offset)
        if length is not None and offset > length:
            raise struct.error("Truncated bundle chunk data")
        self._decoded_chunks.clear()

    def _unpack(self, index: int, raw: bytes) -> bytes:
        chunk = self.chunk_size or 0
        size = min(chunk, (self.size_decompressed or 0) - index * chunk)
        if size <= 0:
            raise ValueError(f"Invalid decoded size for bundle chunk {index}")
        return bytes(ooz.decompress(raw, size))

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

    def _decode_chunk(self, index: int) -> bytes:
        chunks = self.data
        if isinstance(chunks, bytes):
            raise ValueError("Bundle has been decompressed already")
        if index not in self._decoded_chunks:
            raw = self._compressed_chunk(index) if self._source else chunks[index]
            chunks[index] = self._unpack(index, raw)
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
        chunks = b"".join(self._decode_chunk(i) for i in range(first, last + 1))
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
            self._decode_chunk(i)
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


@dataclass(slots=True, eq=False)
class BundleRecord(IndexRecord):
    parent: Index
    name: str
    size: int
    contents: Bundle | None = None

    @property
    def file_name(self) -> str:
        return self.name + ".bundle.bin"

    @property
    def ggpk_path(self) -> str:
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

    def __init__(self, raw: bytes | bytearray, parent: Index, offset: int):
        data = struct.unpack_from("<QIII", raw, offset=offset)

        self.parent: Index = parent
        self.hash: int = data[0]
        self.bundle: BundleRecord = parent.bundles[data[1]]
        self.file_offset: int = data[2]
        self.file_size: int = data[3]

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

    def __init__(self, raw: bytes | bytearray, parent: Index, offset: int):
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
        return map(int, self.parent._file_hashes)

    def __len__(self) -> int:
        return len(self.parent._file_hashes)


@dataclass(frozen=True, slots=True)
class _FileLookup:
    """Group rows by the low 16 hash bits, keeping duplicate hashes in file order."""

    rows: NDArray[np.uint32]
    bounds: NDArray[np.int64]

    @classmethod
    def build(cls, hashes: NDArray[np.uint64]) -> _FileLookup:
        # Sorting short keys is much cheaper than sorting millions of 64-bit hashes.
        keys = hashes.astype(np.uint16)
        rows = keys.argsort(kind="stable").astype(np.uint32)
        bounds = np.empty(65537, dtype=np.int64)
        bounds[0] = 0
        np.cumsum(np.bincount(keys, minlength=65536), out=bounds[1:])
        return cls(rows, bounds)

    def candidates(self, key: int) -> NDArray[np.uint32]:
        bucket = key & 0xFFFF
        return self.rows[self.bounds[bucket] : self.bounds[bucket + 1]]


class Index(Bundle):
    PATH = "Bundles2/_.index.bin"

    def __init__(self, *, sparse_lookup: bool = False) -> None:
        super().__init__()
        self._sparse_lookup = sparse_lookup
        self._sparse_rows: dict[int, int | None] = {}
        self.bundles: dict[int, BundleRecord] = {}
        self.files: FileRecordMap = FileRecordMap(self)
        self._raw = bytearray()
        self._file_offset = 0
        self._directory_offset = 0
        self._paths_offset = 0
        self._directory_data: bytes | None = None
        self._file_hashes: NDArray[np.uint64] = np.empty(0, dtype=np.uint64)
        self._file_lookup: _FileLookup | None = None
        self.hash_algorithm: HASH_ALGORITHM | None = None
        self.hash_seed = 0

    @cached_property
    def directories(self) -> dict[int, DirectoryRecord]:
        """Only directory walks need the directory records and the packed paths."""
        if not self._raw:
            return {}
        records = {}
        for offset in range(self._directory_offset, self._paths_offset, DirectoryRecord.SIZE):
            directory = DirectoryRecord(self._raw, self, offset)
            records[directory.hash] = directory
        return records

    def get_dir_record(self, path: str | bytes) -> DirectoryRecord:
        try:
            return self.directories[self.get_hash(path, type=PATH_TYPES.DIR)]
        except KeyError:
            raise FileNotFoundError(path) from None

    def get_file_record(self, path: str | bytes) -> FileRecord:
        row = self._find_file_row(self.get_hash(path, type=PATH_TYPES.FILE))
        if row is None:
            raise FileNotFoundError(path)
        return self._file_record(row)

    def _get_directory_data(self) -> bytes:
        if self._directory_data is None:
            bundle = Bundle()
            if self._source:
                # The path dictionary is itself a bundle at the end of the index.
                packed = Bundle()
                packed._open_local(self._source)
                size = (packed.size_decompressed or 0) - self._paths_offset
                bundle.read(packed.extract(BundleSpan(self._paths_offset, size)))
            else:
                bundle.read(bytes(memoryview(self._raw)[self._paths_offset :]))
            self._directory_data = bundle.decompress()
        return self._directory_data

    def _find_file_row(self, file_hash: int) -> int | None:
        # Scan the contiguous hashes for small exports. A larger run amortizes
        # grouping them into buckets. Both paths use the last duplicate.
        if self._file_lookup is None:
            if file_hash in self._sparse_rows:
                return self._sparse_rows[file_hash]
            if len(self._sparse_rows) < 64:
                matches = np.flatnonzero(self._file_hashes == file_hash)
                row = int(matches[-1]) if matches.size else None
                self._sparse_rows[file_hash] = row
                return row
            self._file_lookup = _FileLookup.build(self._file_hashes)
            self._sparse_rows.clear()
        rows = self._file_lookup.candidates(file_hash)
        matches = np.flatnonzero(self._file_hashes[rows] == file_hash)
        return int(rows[matches[-1]]) if matches.size else None

    def _file_record(self, row: int) -> FileRecord:
        return FileRecord(self._raw, self, self._file_offset + row * FileRecord.SIZE)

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

    def read_local(self, path: str) -> None:
        """For exports, leave the packed path dictionary on disk until a directory walk."""
        if self._raw:
            raise ValueError("Index bundle has been read already.")
        with open(path, "rb") as stream:
            self._source = os.path.abspath(path)
            self._read(stream, os.fstat(stream.fileno()).st_size)

    def _read(self, buffer: ReadBuffer, length: int | None = None) -> None:
        if self._raw:
            raise ValueError("Index bundle has been read already.")
        raw = self._raw
        chunks = enumerate(self._chunks(buffer, length))

        def require(end: int) -> None:
            # Records can span chunks. Keep a single buffer for the decoded prefix.
            while len(raw) < end:
                try:
                    i, chunk = next(chunks)
                except StopIteration:
                    raise struct.error("Truncated bundle index") from None
                raw.extend(self._unpack(i, chunk))

        def count_at(offset: int) -> int:
            require(offset + 4)
            return struct.unpack_from("<I", raw, offset)[0]

        offset = 4
        for i in range(count_at(0)):
            name_size = count_at(offset)
            start = offset + 4
            size = count_at(start + name_size)
            name = raw[start : start + name_size].decode()
            self.bundles[i] = BundleRecord(self, name, size)
            offset = start + name_size + 4

        file_count = count_at(offset)
        offset += 4
        self._file_offset = offset
        file_end = offset + file_count * FileRecord.SIZE
        count = count_at(file_end)
        self._directory_offset = file_end + 4
        self._paths_offset = self._directory_offset + count * DirectoryRecord.SIZE
        # The nested header must fit, even when the file names are never requested.
        path_chunks = count_at(self._paths_offset + 36)
        header_end = self._paths_offset + 60 + path_chunks * 4
        require(header_end)
        if self._source is None:
            for i, chunk in chunks:
                raw.extend(self._unpack(i, chunk))
        size = (self.size_decompressed or 0) if self._source else len(raw)
        header = BytesIO(raw[self._paths_offset : header_end])
        Bundle()._read_header(header, size - self._paths_offset)

        # Retain one contiguous column for scans. Unpack a row's other fields
        # straight from the original bytes only when a file is actually read.
        hashes = np.ndarray(
            file_count, dtype="<u8", buffer=raw, offset=offset, strides=(FileRecord.SIZE,)
        )
        self._file_hashes = hashes.astype(np.uint64)
        self.__dict__.pop("directories", None)
        if count:
            root = struct.unpack_from("<Q", raw, self._directory_offset)[0]
            if root == 0x07E47507B4A92E53:
                self.hash_algorithm = HASH_ALGORITHM.FNV1A64
            else:
                # Recover the MurmurHash seed by inverting the root hash.
                root ^= root >> 47
                root = (root * 0x5F7A0EA7E59B19BD) % 2**64
                self.hash_algorithm = HASH_ALGORITHM.MURMURHASH64A
                self.hash_seed = root ^ (root >> 47)
        self._sparse_rows.clear()
        if not self._sparse_lookup:
            self._file_lookup = _FileLookup.build(self._file_hashes)

    @staticmethod
    def _make_paths(raw: bytes) -> list[bytes]:
        """Resolve the directory's packed prefix references."""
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
            index -= 1

            end_offset = raw.find(b"\x00", offset)
            if end_offset < 0:
                raise ValueError("Unterminated path in bundle index")
            string = raw[offset:end_offset]
            offset = end_offset + 1

            if index < len(temp):
                string = temp[index] + string

            if base:
                temp.append(string)
            else:
                paths.append(string)

        return paths
