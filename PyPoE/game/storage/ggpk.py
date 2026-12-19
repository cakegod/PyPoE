"""Content.ggpk record headers and directory traversal.

The game filesystem follows directory offsets. Inspection tools can still scan
all record headers in physical order, including free space. Neither reads file
payloads until they are requested.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass
from itertools import starmap
from pathlib import Path
from struct import Struct
from typing import TYPE_CHECKING, ClassVar, NoReturn, cast, final

from typing_extensions import override

from PyPoE.game.storage.common import (
    FILE_SYSTEM_TYPES,
    AbstractFileSystemNode,
    FileSource,
    ParserError,
    ReadBuffer,
    WriteBuffer,
    read_buffer,
)
from PyPoE.game.storage import LocalSpan

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import TextIO

_PREFIX = Struct("<I4s")
_HEADER = Struct("<iqq")
_ENTRY = Struct("<Iq")
_COUNT = Struct("<i")
_NEXT = Struct("<q")
_MIN_RECORD_LENGTH = 8
_GGPK_HEADER_LENGTH = 28
_MIN_FREE_RECORD_LENGTH = 16
_MIN_NAMED_RECORD_LENGTH = 44
_WIDE_VERSION = 4


def _invalid_record(tag: bytes, offset: int) -> NoReturn:
    msg = f"Invalid GGPK record {tag!r} at {offset}"
    raise ParserError(msg)


def _write_all(stream: WriteBuffer, data: bytes) -> None:
    written = stream.write(data)
    if written != len(data):
        msg = f"Short write: {written} of {len(data)} bytes"
        raise OSError(msg)


def _write_text(stream: TextIO, text: str) -> None:
    written = stream.write(text)
    if written != len(text):
        msg = f"Short write: {written} of {len(text)} characters"
        raise OSError(msg)


def _seek(stream: ReadBuffer | WriteBuffer, offset: int) -> None:
    position = stream.seek(offset)
    if position < 0:
        msg = f"Could not seek to {offset}"
        raise OSError(msg)


@dataclass(slots=True)
class Record:
    offset: int
    length: int
    tag: ClassVar[bytes]

    def _prefix(self) -> bytes:
        return _PREFIX.pack(self.length, self.tag)


@dataclass(slots=True)
class GGPKRecord(Record):
    tag: ClassVar[bytes] = b"GGPK"
    version: int
    offsets: tuple[int, int]

    def write(self, stream: WriteBuffer) -> None:
        _write_all(stream, self._prefix() + _HEADER.pack(self.version, *self.offsets))


@dataclass(slots=True)
class FreeRecord(Record):
    tag: ClassVar[bytes] = b"FREE"
    next_free: int

    def write(self, stream: WriteBuffer) -> None:
        _write_all(stream, self._prefix() + _NEXT.pack(self.next_free))


@dataclass(slots=True)
class DirectoryRecordEntry:
    hash: int
    offset: int


@dataclass(slots=True)
class NamedRecord(Record):
    archive: GGPKFile
    name: str
    hash: int

    def _header(self, extra: bytes = b"") -> bytes:
        if not 0 <= self.hash < 1 << 256:
            msg = f"Hash must be 32 bytes, was {(self.hash.bit_length() + 7) // 8} bytes"
            raise ValueError(msg)
        name = (self.name + "\0").encode(self.archive.encoding)
        units = len(name) // self.archive.width
        return self._prefix() + _COUNT.pack(units) + extra + self.hash.to_bytes(32, "big") + name


@dataclass(slots=True)
class DirectoryRecord(NamedRecord):
    tag: ClassVar[bytes] = b"PDIR"
    entries_length: int
    entries: list[DirectoryRecordEntry]

    def write(self, stream: WriteBuffer) -> None:
        header = self._header(_COUNT.pack(self.entries_length))
        if self.entries_length != len(self.entries):
            msg = "Numbers of entries must match with length"
            raise ValueError(msg)
        _write_all(stream, header)
        for entry in self.entries:
            _write_all(stream, _ENTRY.pack(entry.hash, entry.offset))


@dataclass(slots=True)
class FileRecord(NamedRecord):
    tag: ClassVar[bytes] = b"FILE"
    data_start: int

    @property
    def data_length(self) -> int:
        return self.offset + self.length - self.data_start

    def local(self) -> LocalSpan:
        path = self.archive.source
        if not isinstance(path, (str, Path)):
            msg = "The archive has no local path"
            raise TypeError(msg)
        return LocalSpan(str(Path(path).absolute()), self.data_start, self.data_length)

    def write(self, stream: WriteBuffer) -> None:
        _write_all(stream, self._header())

    def extract(self, buffer: ReadBuffer | None = None) -> io.BytesIO:
        if buffer is None:
            with read_buffer(self.archive.source) as stream:
                return self.extract(stream)
        _seek(buffer, self.data_start)
        # Keep a rejected view off the traceback and reject short reads.
        result = io.BytesIO()
        if result.write(buffer.read(self.data_length)) != self.data_length:
            msg = f"Truncated file {self.name}"
            raise ParserError(msg)
        _seek(result, 0)
        return result

    def extract_to(self, directory: str, name: str | None = None) -> None:
        written = Path(directory, name or self.name).write_bytes(self.extract().read())
        if written < 0:
            msg = "Could not write extracted file"
            raise OSError(msg)


Content = FileRecord | DirectoryRecord
ArchiveRecord = Content | GGPKRecord | FreeRecord


@final
class DirectoryNode(AbstractFileSystemNode):
    __slots__ = ("hash", "record")
    record: Content
    hash: int | None

    def __init__(
        self, parent: DirectoryNode | None, record: Content, entry_hash: int | None
    ) -> None:
        super().__init__(
            parent, FILE_SYSTEM_TYPES.GGPK, isinstance(record, FileRecord), record.name
        )
        self.record = record
        self.hash = entry_hash

    @property
    @override
    def data(self) -> bytes:
        if not isinstance(self.record, FileRecord):
            msg = "Only files can have their data extracted"
            raise TypeError(msg)
        return self.record.extract().read()


class GGPKFile:
    size: int
    version: int
    lazy: bool

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self.directory: DirectoryNode | None = None
        self.records: dict[int, ArchiveRecord] = {}
        self.source: FileSource = b""
        self.size = 0
        self.version = 2
        self.lazy = False
        self._children: dict[int, tuple[dict[str, Content], dict[str, Content]]] = {}

    @property
    def width(self) -> int:
        return _WIDE_VERSION if self.version == _WIDE_VERSION else 2

    @property
    def encoding(self) -> str:
        return "utf-32-le" if self.version == _WIDE_VERSION else "utf-16-le"

    def read(self, file_path_or_raw: FileSource, *, lazy: bool = False) -> None:
        self._reset()
        self.lazy = lazy
        self.source = (
            str(Path(file_path_or_raw).absolute())
            if isinstance(file_path_or_raw, (str, Path))
            else file_path_or_raw
        )
        with read_buffer(self.source) as stream:
            self.size = stream.seek(0, os.SEEK_END)
            header = self._record(stream, 0)
            if not isinstance(header, GGPKRecord):
                msg = "First record is not a GGPKRecord"
                raise ParserError(msg)
            self.version = header.version
            if not lazy:
                offset = header.length
                while offset < self.size:
                    offset += self._record(stream, offset).length

    @staticmethod
    def _parse_ggpk_record(stream: ReadBuffer, offset: int, length: int, tag: bytes) -> GGPKRecord:
        if offset != 0 or length != _GGPK_HEADER_LENGTH:
            _invalid_record(tag, offset)
        version, first, second = cast(
            "tuple[int, int, int]", _HEADER.unpack(stream.read(_HEADER.size))
        )
        return GGPKRecord(offset, length, version, (first, second))

    @staticmethod
    def _parse_free_record(stream: ReadBuffer, offset: int, length: int, tag: bytes) -> FreeRecord:
        if length < _MIN_FREE_RECORD_LENGTH:
            _invalid_record(tag, offset)
        next_free = cast("tuple[int]", _NEXT.unpack(stream.read(8)))[0]
        return FreeRecord(offset, length, next_free)

    def _parse_named_record(
        self, stream: ReadBuffer, offset: int, length: int, tag: bytes
    ) -> FileRecord | DirectoryRecord:
        if length < _MIN_NAMED_RECORD_LENGTH:
            _invalid_record(tag, offset)
        units = cast("tuple[int]", _COUNT.unpack(stream.read(4)))[0]
        count = cast("tuple[int]", _COUNT.unpack(stream.read(4)))[0] if tag == b"PDIR" else 0
        name_size = self.width * units
        remaining = offset + length - stream.tell() - 32 - name_size
        if (
            units < 1
            or remaining < 0
            or count < 0
            or (tag == b"PDIR" and remaining != _ENTRY.size * count)
        ):
            msg = f"Invalid {tag!r} header at {offset}"
            raise ParserError(msg)
        digest = int.from_bytes(stream.read(32), "big")
        text = stream.read(name_size).decode(self.encoding)
        if (
            not text.endswith("\0")
            or any(c in text[:-1] for c in "/\\\0")
            or text[:-1] in {".", ".."}
        ):
            msg = f"Invalid GGPK name at {offset}"
            raise ParserError(msg)
        if tag == b"FILE":
            return FileRecord(offset, length, self, text[:-1], digest, stream.tell())
        entries = list(starmap(DirectoryRecordEntry, _ENTRY.iter_unpack(stream.read(remaining))))
        return DirectoryRecord(offset, length, self, text[:-1], digest, count, entries)

    def _record(self, stream: ReadBuffer, offset: int) -> ArchiveRecord:
        if offset in self.records:
            return self.records[offset]
        if offset < 0 or offset + _PREFIX.size > self.size:
            msg = f"Invalid GGPK offset {offset}"
            raise ParserError(msg)
        _seek(stream, offset)
        length, tag = cast("tuple[int, bytes]", _PREFIX.unpack(stream.read(_PREFIX.size)))
        if length < _MIN_RECORD_LENGTH or offset + length > self.size:
            msg = f"Invalid GGPK record length {length} at {offset}"
            raise ParserError(msg)
        if tag == b"GGPK":
            record: ArchiveRecord = self._parse_ggpk_record(stream, offset, length, tag)
        elif tag == b"FREE":
            record = self._parse_free_record(stream, offset, length, tag)
        elif tag in {b"FILE", b"PDIR"}:
            record = self._parse_named_record(stream, offset, length, tag)
        else:
            _invalid_record(tag, offset)
        self.records[offset] = record
        return record

    def _root(self, stream: ReadBuffer) -> DirectoryRecord:
        header = self.records.get(0)
        if not isinstance(header, GGPKRecord):
            msg = "Read the archive first"
            raise ParserError(msg)
        for offset in header.offsets:
            if offset:
                record = self._record(stream, offset)
                if isinstance(record, DirectoryRecord):
                    return record
        msg = "GGPKRecord does not contain a directory"
        raise ParserError(msg)

    def _entries(
        self, stream: ReadBuffer, directory: DirectoryRecord
    ) -> Iterator[tuple[int, Content]]:
        # Yield the last disk entry first so lookups (setdefault) keep the last
        # match; directory walks reverse the stack again to follow disk order.
        for entry in reversed(directory.entries):
            if not self.lazy and entry.offset not in self.records:
                continue
            record = self._record(stream, entry.offset)
            if not isinstance(record, (DirectoryRecord, FileRecord)):
                msg = "Directory entry does not point to a file or directory"
                raise ParserError(msg)
            yield entry.hash, record

    def _child_maps(
        self, stream: ReadBuffer, directory: DirectoryRecord
    ) -> tuple[dict[str, Content], dict[str, Content]]:
        cached = self._children.get(directory.offset)
        if cached is not None:
            return cached
        exact: dict[str, Content] = {}
        folded: dict[str, Content] = {}
        for _, child in self._entries(stream, directory):
            if child.name not in exact:
                exact[child.name] = child
            if child.name.casefold() not in folded:
                folded[child.name.casefold()] = child
        cached = exact, folded
        self._children[directory.offset] = cached
        return cached

    def file(self, path: str) -> FileRecord:
        """Resolve only the directories on this path and cache their headers.

        Returns:
            The computed value.

        Raises:
            FileNotFoundError: Raised when the operation cannot complete.
            ParserError: Raised when the operation cannot complete.
        """
        with read_buffer(self.source) as stream:
            record: Content = self._root(stream)
            seen: set[int] = set()
            for part in filter(None, path.replace("\\", "/").split("/")):
                if not isinstance(record, DirectoryRecord):
                    raise FileNotFoundError(path)
                if record.offset in seen:
                    msg = "Cyclic GGPK directory"
                    raise ParserError(msg)
                seen.add(record.offset)
                exact, folded = self._child_maps(stream, record)
                child = exact.get(part)
                if child is None:
                    child = folded.get(part.casefold())
                if child is None:
                    raise FileNotFoundError(path)
                record = child
            if not isinstance(record, FileRecord):
                raise FileNotFoundError(path)
            return record

    def __getitem__(self, item: str) -> DirectoryNode:
        root = self.directory or self.build_directory()
        node = root if item == "ROOT" else root[item]
        if not isinstance(node, DirectoryNode):
            raise FileNotFoundError(item)
        return node

    def build_directory(self) -> DirectoryNode:
        with read_buffer(self.source) as stream:
            root = DirectoryNode(None, self._root(stream), None)
            pending = [root]
            seen: set[int] = set()
            while pending:
                node = pending.pop()
                directory = node.record
                if not isinstance(directory, DirectoryRecord):
                    continue
                if directory.offset in seen:
                    msg = "Repeated GGPK directory"
                    raise ParserError(msg)
                seen.add(directory.offset)
                for entry_hash, record in self._entries(stream, directory):
                    if record.name in node.children:
                        continue
                    child = DirectoryNode(node, record, entry_hash)
                    node.children[record.name] = child
                    if child.is_directory:
                        pending.append(child)
        self.directory = root
        return root

    def _hashes(self) -> dict[str, int]:
        root = self.directory or self.build_directory()
        return {
            node.get_path(): node.record.hash
            for node, _ in root.iter_tree()
            if isinstance(node, DirectoryNode) and node.is_file
        }

    def diff(
        self, other_ggpk: GGPKFile, out_file: str | None = None
    ) -> tuple[list[str], list[str], list[str]]:
        first, second = self._hashes(), other_ggpk._hashes()
        new = sorted(first.keys() - second.keys())
        removed = sorted(second.keys() - first.keys())
        changed = [key for key in sorted(first) if key in second and first[key] != second[key]]
        if out_file:
            with Path(out_file).open("w", encoding="utf-8") as stream:
                _write_text(stream, "Diff between two ggpk files\n\n")
                for header, paths in (
                    ("New files", new),
                    ("Removed files", removed),
                    ("Changed files", changed),
                ):
                    _write_text(stream, f"\n{'=' * 80}\n{header}\n\n")
                    stream.writelines(path + "\n" for path in paths)
        return new, removed, changed
