"""Read the game's chunked bundles and look up files in their packed index."""

import os
import struct
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property
from io import BytesIO
from itertools import accumulate
from pathlib import Path
from threading import current_thread, main_thread
from typing import TYPE_CHECKING, ClassVar, cast, final, override

import numpy as np
lazy import ooz

from pypoe.game.storage import LocalSpan
from pypoe.game.storage.common import AbstractFileReadOnly, FileSource, ReadBuffer
from pypoe.support.mixins import ReprMixin
from pypoe.support.murmur2 import murmur2_64a

if TYPE_CHECKING:
    from numpy.typing import NDArray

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


class HashAlgorithm(IntEnum):
    FNV1A64 = 1
    MURMURHASH64A = 2


HASH_ALGORITHM = HashAlgorithm


class EncodeTypesHex(IntEnum):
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


ENCODE_TYPES_HEX = EncodeTypesHex


class EncodeTypes(IntEnum):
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


ENCODE_TYPES = EncodeTypes
_HEADER = struct.Struct("<IIIIIQQIIIIII")
_SPARSE_LOOKUP_LIMIT = 64
_FNV1A_ROOT = 0x07E47507B4A92E53


_DECODE_WORKERS = min(2, os.process_cpu_count() or 1)
_PARALLEL_CHUNKS = 16
_CACHED_CHUNKS = 4


class Bundle(AbstractFileReadOnly[None]):
    def __init__(self, *, source: Callable[[int, int], bytes] | None = None) -> None:
        super().__init__()
        self.uncompressed_size: int = 0
        self.data_size: int = 0
        self.head_size: int = 0
        self.encoder: EncodeTypes | None = None
        self.unknown: int | None = None
        self.size_decompressed: int | None = None
        self.size_compressed: int | None = None
        self.entry_count: int | None = None
        self.chunk_size: int | None = None
        self.unknown3: int | None = None
        self.unknown4: int | None = None
        self.unknown5: int | None = None
        self.unknown6: int | None = None
        self.chunks: tuple[int, ...] = ()
        self.data: dict[int, bytes] | bytes = {}
        self._decoded_chunks: set[int] = set()
        self._source: LocalSpan | Callable[[int, int], bytes] | None = source
        self._offsets: list[int] = []

    @property
    def is_decompressed(self) -> bool:
        return isinstance(self.data, bytes)

    @override
    def _read(
        self,
        buffer: ReadBuffer,
        *_args: object,
        **_kwargs: object,
    ) -> None:
        if self.is_decompressed:
            raise ValueError("Bundle has been decompressed already")

        self._source = None
        self.read_header(buffer)
        self.data = {i: self._chunk(buffer, size) for i, size in enumerate(self.chunks)}

    @staticmethod
    def _chunk(stream: ReadBuffer, size: int) -> bytes:
        raw = stream.read(size)
        if len(raw) != size:
            raise struct.error("Truncated bundle chunk data")
        return raw

    def verify_file(self, path: str) -> int:
        """Check every compressed chunk without keeping the decoded payload.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        with Path(path).open("rb") as stream:
            self.read_header(stream, os.fstat(stream.fileno()).st_size)
            sizes = self.chunks
            chunks = (self._chunk(stream, size) for size in sizes)
            size = sum(map(len, self._decode(range(len(sizes)), chunks)))
        if not bool(size) or size != self.size_decompressed:
            raise ValueError(f"Expected {self.size_decompressed} decoded bytes, got {size}")
        return size

    def open_local(self, path: str | Path | LocalSpan) -> None:
        source = LocalSpan.from_path(path)
        with source.open() as stream:
            self.read_header(stream, source.length)
        self._source = source
        self.data = {}

    def read_header(self, buffer: ReadBuffer, length: int | None = None) -> None:
        if length is not None and length < _HEADER.size:
            raise struct.error("Truncated bundle header")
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
        ) = cast("tuple[int, ...]", _HEADER.unpack(buffer.read(_HEADER.size)))
        self.encoder = EncodeTypes(encoder)
        size = 4 * self.entry_count
        offset = _HEADER.size + size
        if length is not None and offset > length:
            raise struct.error("Truncated bundle chunk table")
        self.chunks = struct.unpack(f"<{self.entry_count}I", buffer.read(size))
        self._offsets = list(accumulate(self.chunks, initial=offset))
        if length is not None and self._offsets[-1] > length:
            raise struct.error("Truncated bundle chunk data")
        self._decoded_chunks.clear()

    def _unpack(self, index: int, raw: bytes) -> bytes:
        chunk = self.chunk_size or 0
        size = min(chunk, (self.size_decompressed or 0) - index * chunk)
        if size <= 0:
            raise ValueError(f"Invalid decoded size for bundle chunk {index}")
        return ooz.decompress(raw, size)

    def _decode(self, indices: Sequence[int], blocks: Iterator[bytes]) -> Iterator[bytes]:
        # Only the caller reads the stream and updates the cache. Older pyooz holds the GIL.
        if (
            len(indices) < _PARALLEL_CHUNKS
            or _DECODE_WORKERS <= 1
            or current_thread() is not main_thread()
            or not getattr(ooz, "RELEASES_GIL", False)
        ):
            yield from map(self._unpack, indices, blocks, strict=True)
            return
        with ThreadPoolExecutor(max_workers=_DECODE_WORKERS) as pool:
            yield from pool.map(self._unpack, indices, blocks, buffersize=2 * _DECODE_WORKERS)

    def extract(self, span: BundleSpan) -> bytes:
        """Decode only the chunks intersecting a file, then trim the ends.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        if isinstance(self.data, bytes):
            return span.extract(self.data)
        if not bool(self.chunk_size) or self.size_decompressed is None:
            raise ValueError("Bundle does not contain a loaded chunk table")
        if span.end > self.size_decompressed:
            raise ValueError("Indexed file extends past the unpacked bundle")
        if not bool(span.size):
            return b""
        first, offset = divmod(span.offset, self.chunk_size)
        last = (span.end - 1) // self.chunk_size
        return BundleSpan(offset, span.size).extract(self.decompress(first, last + 1))

    def _blocks(
        self, chunks: dict[int, bytes], sizes: tuple[int, ...], missing: list[int]
    ) -> Generator[bytes]:
        source = self._source
        if isinstance(source, LocalSpan):
            with source.open() as stream:
                for i in missing:
                    if stream.seek(source.start + self._offsets[i]) < 0:
                        raise OSError("Could not seek in bundle")
                    yield self._chunk(stream, sizes[i])
        elif source is None:
            yield from map(chunks.__getitem__, missing)
        else:
            for i in missing:
                yield source(self._offsets[i], sizes[i])

    def decompress(self, start: int = 0, end: int | None = None) -> bytes:
        """Return decoded chunks [start, end), opening a local source at most once.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        sizes = self.chunks
        if not bool(sizes) or not bool(self.chunk_size):
            raise ValueError("Bundle does not contain a loaded chunk table")
        if end is None:
            end = len(sizes)
        if not 0 <= start <= end <= len(sizes):
            raise ValueError("Invalid bundle chunk range")
        chunks = self.data
        if isinstance(chunks, bytes):
            return chunks[start * self.chunk_size : end * self.chunk_size]

        requested = range(start, end)
        missing = [i for i in requested if i not in self._decoded_chunks]
        if bool(missing):
            with closing(self._blocks(chunks, sizes, missing)) as blocks:
                for i, block in zip(missing, self._decode(missing, blocks), strict=True):
                    chunks[i] = block
                    self._decoded_chunks.add(i)
        payload = b"".join(chunks[i] for i in requested)
        if len(requested) == len(sizes):
            self.data = payload
            self._decoded_chunks.clear()
        # Nearby files share boundary chunks. Only discard blocks we can reread.
        elif bool(self._source) and len(chunks) > _CACHED_CHUNKS:
            for i in list(chunks)[:-_CACHED_CHUNKS]:
                del chunks[i]
                self._decoded_chunks.remove(i)
        return payload

    @property
    def payload(self) -> bytes:
        data = self.data
        if not isinstance(data, bytes):
            raise TypeError("Bundle has not been decompressed")
        return data


class PathTypes(IntEnum):
    DIR = 1
    FILE = 2


PATH_TYPES = PathTypes


class IndexRecord(ReprMixin):
    __slots__: ClassVar[tuple[str, ...]] = ()
    SIZE: ClassVar[int] = 0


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

    def read(self, file_path_or_raw: FileSource | LocalSpan, *, decompress: bool = True) -> None:
        """Load a memory buffer or read local compressed chunks as needed."""
        if self.contents is None:
            contents = Bundle()
            if isinstance(file_path_or_raw, (str, Path, LocalSpan)):
                contents.open_local(file_path_or_raw)
            else:
                contents.read(file_path_or_raw)
            self.contents = contents
        if decompress:
            self.contents.data = self.contents.decompress()


@dataclass(frozen=True, slots=True)
class BundleSpan:
    """A file's byte range within its decompressed bundle."""

    offset: int
    size: int

    def __post_init__(self) -> None:
        if self.offset < 0 or self.size < 0:
            raise ValueError("Invalid bundle span")

    @property
    def end(self) -> int:
        return self.offset + self.size

    def extract(self, payload: bytes) -> bytes:
        if self.end > len(payload):
            raise ValueError("Indexed file extends past the unpacked bundle")
        return payload[self.offset : self.end]


_ENTRY = struct.Struct("<QIII")


@final
class FileRecord(IndexRecord):
    """Location of a file within its bundle, unpacked on demand."""

    __slots__: ClassVar[tuple[str, ...]] = (
        "bundle",
        "file_offset",
        "file_size",
        "hash",
        "parent",
    )
    _REPR_EXTRA_ATTRIBUTES: ClassVar[dict[str, str | None]] = dict.fromkeys(__slots__)
    SIZE: ClassVar[int] = _ENTRY.size

    def __init__(self, raw: bytes | bytearray, parent: Index, offset: int) -> None:
        self.parent = parent
        self.hash, bundle, self.file_offset, self.file_size = cast(
            "tuple[int, int, int, int]", _ENTRY.unpack_from(raw, offset)
        )
        try:
            self.bundle = parent.bundles[bundle]
        except KeyError:
            raise ValueError(f"Unknown bundle {bundle} in file index") from None

    @property
    def span(self) -> BundleSpan:
        return BundleSpan(self.file_offset, self.file_size)

    def get_file(self) -> bytes:
        """Extract this file from its loaded bundle.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        contents = self.bundle.contents
        if contents is None:
            raise ValueError(f"Bundle {self.bundle.file_name!r} is not loaded")
        return contents.extract(self.span)


@final
class DirectoryRecord(IndexRecord):
    """Location of a directory's prefix-compressed paths in the index."""

    __slots__: ClassVar[tuple[str, ...]] = (
        "_path",
        "_paths",
        "hash",
        "offset",
        "parent",
        "size",
        "unknown",
    )
    _REPR_EXTRA_ATTRIBUTES: ClassVar[dict[str, str | None]] = dict.fromkeys(__slots__)
    SIZE: ClassVar[int] = _ENTRY.size

    def __init__(self, raw: bytes | bytearray, parent: Index, offset: int) -> None:
        self.parent = parent
        self.hash, self.offset, self.size, self.unknown = cast(
            "tuple[int, int, int, int]", _ENTRY.unpack_from(raw, offset)
        )
        self._paths: list[bytes] | None = None
        self._path: str | None = None

    @property
    def loaded_paths(self) -> list[bytes] | None:
        return self._paths

    def _path_bytes(self, *, first_only: bool = False) -> list[bytes]:
        if self._paths is not None:
            return self._paths
        raw = self.parent.directory_bundle.extract(BundleSpan(self.offset, self.size))
        paths = self.parent.make_paths(raw, first_only=first_only)
        if not first_only:
            self._paths = paths
        return paths

    @property
    def path(self) -> str:
        """A directory scan needs only its first full path, even for huge folders."""
        if self._path is None:
            paths = self._path_bytes(first_only=True)
            self._path = paths[0].decode().rsplit("/", 1)[0] if bool(paths) else ""
        return self._path

    @property
    def paths(self) -> list[str]:
        return [path.decode() for path in self._path_bytes()]

    @property
    def files(self) -> list[str]:
        return [path.rsplit(b"/", 1)[-1].decode() for path in self._path_bytes()]


def fnv1a_64(data: bytes) -> int:
    """Compute the unsigned 64-bit FNV-1a hash used in older bundle indexes.

    Returns:
        The computed value.
    """
    value = 0xCBF29CE484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return value


@dataclass(slots=True, eq=False)
class FileRecordMap(Mapping[int, FileRecord]):
    """Mapping of file hash to a record built on demand."""

    parent: Index

    @override
    def __getitem__(self, key: int) -> FileRecord:
        row = self.parent.find_file_row(key)
        if row is None:
            raise KeyError(key)
        return self.parent.file_record(row)

    @override
    def __iter__(self) -> Iterator[int]:
        return map(int, self.parent.file_hashes)

    @override
    def __len__(self) -> int:
        return len(self.parent.file_hashes)


_NP_CUMSUM = cast("Callable[[NDArray[np.int64]], NDArray[np.int64]]", vars(np)["cumsum"])
_NP_FLATNONZERO = cast("Callable[[NDArray[np.bool_]], NDArray[np.intp]]", vars(np)["flatnonzero"])


def _last_match(matches: NDArray[np.intp]) -> int | None:
    return cast("int", matches[-1]) if bool(matches.size) else None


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
        counts = cast("NDArray[np.int64]", np.bincount(keys, minlength=65536))
        bounds[1:] = _NP_CUMSUM(counts)
        return cls(rows, bounds)

    def candidates(self, key: int) -> NDArray[np.uint32]:
        bucket = key & 0xFFFF
        return self.rows[self.bounds[bucket] : self.bounds[bucket + 1]]


class Index(Bundle):
    PATH: ClassVar[str] = "Bundles2/_.index.bin"
    _sparse_lookup: bool
    _sparse_rows: dict[int, int | None]
    bundles: dict[int, BundleRecord]
    files: FileRecordMap
    _raw: bytearray
    _file_offset: int
    _directory_offset: int
    _paths_offset: int
    file_hashes: NDArray[np.uint64]
    _file_lookup: _FileLookup | None
    hash_algorithm: HashAlgorithm | None
    hash_seed: int

    def __init__(self, *, sparse_lookup: bool = False) -> None:
        super().__init__()
        self._sparse_lookup = sparse_lookup
        self._sparse_rows = {}
        self.bundles = {}
        self.files = FileRecordMap(self)
        self._raw = bytearray()
        self._file_offset = 0
        self._directory_offset = 0
        self._paths_offset = 0
        self.directory_bundle: Bundle = Bundle(source=self._path_block)
        self.file_hashes = np.empty(0, dtype=np.uint64)
        self._file_lookup = None
        self.hash_algorithm = None
        self.hash_seed = 0

    @cached_property
    def directories(self) -> dict[int, DirectoryRecord]:
        """Only directory walks need the directory records and the packed paths."""
        if not bool(self._raw):
            return {}
        records: dict[int, DirectoryRecord] = {}
        for offset in range(self._directory_offset, self._paths_offset, DirectoryRecord.SIZE):
            directory = DirectoryRecord(self._raw, self, offset)
            records[directory.hash] = directory
        return records

    def get_dir_record(self, path: str | bytes) -> DirectoryRecord:
        try:
            return self.directories[self.get_hash(path, path_type=PathTypes.DIR)]
        except KeyError:
            raise FileNotFoundError(path) from None

    def get_file_record(self, path: str | bytes) -> FileRecord:
        try:
            return self.files[self.get_hash(path, path_type=PathTypes.FILE)]
        except KeyError:
            raise FileNotFoundError(path) from None

    def _path_block(self, offset: int, size: int) -> bytes:
        # The file names form a second bundle inside the decompressed index.
        start = self._paths_offset + offset
        if start + size <= len(self._raw):
            return bytes(memoryview(self._raw)[start : start + size])
        return self.extract(BundleSpan(start, size))

    def find_file_row(self, file_hash: int) -> int | None:
        # Scan the contiguous hashes for small exports. A larger run amortizes
        # grouping them into buckets. Both paths use the last duplicate.
        if self._file_lookup is None:
            if file_hash in self._sparse_rows:
                return self._sparse_rows[file_hash]
            if len(self._sparse_rows) < _SPARSE_LOOKUP_LIMIT:
                mask = cast("NDArray[np.bool_]", self.file_hashes == file_hash)
                matches = _NP_FLATNONZERO(mask)
                row = _last_match(matches)
                self._sparse_rows[file_hash] = row
                return row
            self._file_lookup = _FileLookup.build(self.file_hashes)
            self._sparse_rows.clear()
        rows = self._file_lookup.candidates(file_hash)
        mask = cast("NDArray[np.bool_]", self.file_hashes[rows] == file_hash)
        matches = _NP_FLATNONZERO(mask)
        index = _last_match(matches)
        return cast("int", rows[index]) if index is not None else None

    def file_record(self, row: int) -> FileRecord:
        return FileRecord(self._raw, self, self._file_offset + row * FileRecord.SIZE)

    def get_hash(self, path: str | bytes, path_type: PathTypes | None = None) -> int:
        """Hash client paths. Only legacy directory names are case-sensitive.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        if isinstance(path, str):
            path = path.encode()
        if path.endswith(b"/"):
            path = path.strip(b"/")
            if path_type is None:
                path_type = PathTypes.DIR
        if self.hash_algorithm == HashAlgorithm.MURMURHASH64A:
            return murmur2_64a(path.lower(), self.hash_seed)
        if self.hash_algorithm == HashAlgorithm.FNV1A64:
            if path_type != PathTypes.DIR:
                path = path.lower()
            return fnv1a_64(path + b"++")
        raise ValueError("Bundle index does not identify a path hash algorithm")

    def read_local(self, path: str | Path | LocalSpan) -> None:
        """Leave the packed path dictionary in the source until a directory walk.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        if bool(self._raw):
            raise ValueError("Index bundle has been read already.")
        self._source: LocalSpan | Callable[[int, int], bytes] | None = LocalSpan.from_path(path)
        with self._source.open() as stream:
            self._read(stream, self._source.length)

    def _read_bundle_table(self, raw: bytearray, count_at: Callable[[int], int]) -> int:
        count = count_at(0)
        offset = 4
        for i in range(count):
            name_size = count_at(offset)
            start = offset + 4
            size = count_at(start + name_size)
            name = raw[start : start + name_size].decode()
            self.bundles[i] = BundleRecord(self, name, size)
            offset = start + name_size + 4
        return offset

    def _detect_hash_algorithm(self, raw: bytearray) -> None:
        root = struct.unpack_from("<Q", raw, self._directory_offset)[0]
        if root == _FNV1A_ROOT:
            self.hash_algorithm = HashAlgorithm.FNV1A64
            return
        # Recover the MurmurHash seed by inverting the root hash.
        root ^= root >> 47
        root = (root * 0x5F7A0EA7E59B19BD) % 2**64
        self.hash_algorithm = HashAlgorithm.MURMURHASH64A
        self.hash_seed = root ^ (root >> 47)

    def _finish_read(
        self,
        raw: bytearray,
        file_count: int,
        directory_count: int,
        header_end: int,
    ) -> None:
        size = (self.size_decompressed or 0) if bool(self._source) else len(raw)
        header = BytesIO(raw[self._paths_offset : header_end])
        self.directory_bundle.read_header(header, size - self._paths_offset)
        # Retain one contiguous column for scans. Unpack a row's other fields
        # straight from the original bytes only when a file is actually read.
        hashes = np.ndarray(
            file_count,
            dtype="<u8",
            buffer=raw,
            offset=self._file_offset,
            strides=(FileRecord.SIZE,),
        )
        self.file_hashes = hashes.astype(np.uint64)
        self.__dict__.pop("directories", None)
        if bool(directory_count):
            self._detect_hash_algorithm(raw)
        self._sparse_rows.clear()
        if not self._sparse_lookup:
            self._file_lookup = _FileLookup.build(self.file_hashes)

    @override
    def _read(self, buffer: ReadBuffer, *args: object, **kwargs: object) -> None:
        length_value = args[0] if bool(args) else kwargs.get("length")
        if length_value is not None and not isinstance(length_value, int):
            raise TypeError("Bundle length must be an integer")
        length: int | None = length_value
        if bool(self._raw):
            raise ValueError("Index bundle has been read already.")
        raw = self._raw
        self.read_header(buffer, length)
        sizes = self.chunks
        consumed = 0

        def append(stop: int) -> None:
            nonlocal consumed
            indices = range(consumed, stop)
            blocks = (self._chunk(buffer, sizes[i]) for i in indices)
            for decoded in self._decode(indices, blocks):
                raw.extend(decoded)
            consumed = stop

        def require(end: int) -> None:
            # Never prefetch the optional path dictionary from a local index.
            while len(raw) < end:
                if consumed == len(sizes) or not bool(self.chunk_size):
                    raise struct.error("Truncated bundle index")
                count = (end - len(raw) + self.chunk_size - 1) // self.chunk_size
                append(min(len(sizes), consumed + count))

        def count_at(offset: int) -> int:
            require(offset + 4)
            return struct.unpack_from("<I", raw, offset)[0]

        offset = self._read_bundle_table(raw, count_at)
        file_count = count_at(offset)
        offset += 4
        self._file_offset = offset
        file_end = offset + file_count * FileRecord.SIZE
        count = count_at(file_end)
        self._directory_offset = file_end + 4
        self._paths_offset = self._directory_offset + count * DirectoryRecord.SIZE
        # The nested header must fit, even when the file names are never requested.
        path_chunks = count_at(self._paths_offset + 36)
        header_end = self._paths_offset + _HEADER.size + path_chunks * 4
        require(header_end)
        if self._source is None:
            append(len(sizes))
        self._finish_read(raw, file_count, count, header_end)

    @staticmethod
    def make_paths(raw: bytes, *, first_only: bool = False) -> list[bytes]:
        """Resolve the directory's packed prefix references.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        temp: list[bytes] = []
        paths: list[bytes] = []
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
                if first_only:
                    break

        return paths
