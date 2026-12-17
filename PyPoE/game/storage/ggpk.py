"""Content.ggpk record headers and directory traversal.

The game filesystem follows directory offsets. Inspection tools can still scan
all record headers in physical order, including free space. Neither reads file
payloads until they are requested.
"""

from __future__ import annotations

import io
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from struct import Struct
from typing import ClassVar

from PyPoE.game.formats.common import (
    FILE_SYSTEM_TYPES,
    AbstractFileSystemNode,
    FileSource,
    ParserError,
    ReadBuffer,
    WriteBuffer,
    read_buffer,
)
from PyPoE.game.storage import LocalSpan

_PREFIX = Struct("<I4s")
_HEADER = Struct("<iqq")
_ENTRY = Struct("<Iq")
_COUNT = Struct("<i")
_NEXT = Struct("<q")


@dataclass(slots=True)
class Record:
    offset: int
    length: int
    tag: ClassVar[bytes]

    def _prefix(self) -> bytes:
        return _PREFIX.pack(self.length, self.tag)


@dataclass(slots=True)
class GGPKRecord(Record):
    tag = b"GGPK"
    version: int
    offsets: tuple[int, int]

    def write(self, stream: WriteBuffer) -> None:
        stream.write(self._prefix() + _HEADER.pack(self.version, *self.offsets))


@dataclass(slots=True)
class FreeRecord(Record):
    tag = b"FREE"
    next_free: int

    def write(self, stream: WriteBuffer) -> None:
        stream.write(self._prefix() + _NEXT.pack(self.next_free))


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
            raise ValueError(
                f"Hash must be 32 bytes, was {(self.hash.bit_length() + 7) // 8} bytes"
            )
        name = (self.name + "\0").encode(self.archive.encoding)
        units = len(name) // self.archive.width
        return self._prefix() + _COUNT.pack(units) + extra + self.hash.to_bytes(32, "big") + name


@dataclass(slots=True)
class DirectoryRecord(NamedRecord):
    tag = b"PDIR"
    entries_length: int
    entries: list[DirectoryRecordEntry]

    def write(self, stream: WriteBuffer) -> None:
        header = self._header(_COUNT.pack(self.entries_length))
        if self.entries_length != len(self.entries):
            raise ValueError("Numbers of entries must match with length")
        stream.write(header)
        for entry in self.entries:
            stream.write(_ENTRY.pack(entry.hash, entry.offset))


@dataclass(slots=True)
class FileRecord(NamedRecord):
    tag = b"FILE"
    data_start: int

    @property
    def data_length(self) -> int:
        return self.offset + self.length - self.data_start

    def local(self) -> LocalSpan:
        path = self.archive.source
        if not isinstance(path, (str, Path)):
            raise ValueError("The archive has no local path")
        return LocalSpan(os.path.abspath(path), self.data_start, self.data_length)

    def write(self, stream: WriteBuffer) -> None:
        stream.write(self._header())

    def extract(self, buffer: ReadBuffer | None = None) -> io.BytesIO:
        if buffer is None:
            with read_buffer(self.archive.source) as stream:
                return self.extract(stream)
        buffer.seek(self.data_start)
        # Keep a rejected view off the traceback and reject short reads.
        result = io.BytesIO()
        if result.write(buffer.read(self.data_length)) != self.data_length:
            raise ParserError(f"Truncated file {self.name}")
        result.seek(0)
        return result

    def extract_to(self, directory: str, name: str | None = None) -> None:
        Path(directory, name or self.name).write_bytes(self.extract().read())


Content = FileRecord | DirectoryRecord
ArchiveRecord = Content | GGPKRecord | FreeRecord


class DirectoryNode(AbstractFileSystemNode):
    __slots__ = ("record", "hash")

    def __init__(self, parent: DirectoryNode | None, record: Content, entry_hash: int | None):
        super().__init__(
            parent, FILE_SYSTEM_TYPES.GGPK, isinstance(record, FileRecord), record.name
        )
        self.record = record
        self.hash = entry_hash

    @property
    def data(self) -> bytes:
        if not isinstance(self.record, FileRecord):
            raise ValueError("Only files can have their data extracted")
        return self.record.extract().read()


class GGPKFile:
    def __init__(self) -> None:
        self.directory: DirectoryNode | None = None
        self.records: dict[int, ArchiveRecord] = {}
        self.source: FileSource = b""
        self.size = 0
        self.version = 2
        self.lazy = False
        self._children: dict[int, tuple[dict[str, Content], dict[str, Content]]] = {}

    @property
    def width(self) -> int:
        return 4 if self.version == 4 else 2

    @property
    def encoding(self) -> str:
        return "utf-32-le" if self.version == 4 else "utf-16-le"

    def read(self, file_path_or_raw: FileSource, *, lazy: bool = False) -> None:
        self.__init__()
        self.lazy = lazy
        self.source = (
            os.path.abspath(file_path_or_raw)
            if isinstance(file_path_or_raw, (str, Path))
            else file_path_or_raw
        )
        with read_buffer(self.source) as stream:
            self.size = stream.seek(0, os.SEEK_END)
            header = self._record(stream, 0)
            if not isinstance(header, GGPKRecord):
                raise ParserError("First record is not a GGPKRecord")
            self.version = header.version
            if not lazy:
                offset = header.length
                while offset < self.size:
                    offset += self._record(stream, offset).length

    def _record(self, stream: ReadBuffer, offset: int) -> ArchiveRecord:
        if offset in self.records:
            return self.records[offset]
        if offset < 0 or offset + _PREFIX.size > self.size:
            raise ParserError(f"Invalid GGPK offset {offset}")
        stream.seek(offset)
        length, tag = _PREFIX.unpack(stream.read(_PREFIX.size))
        if length < 8 or offset + length > self.size:
            raise ParserError(f"Invalid GGPK record length {length} at {offset}")
        record: ArchiveRecord
        if tag == b"GGPK" and offset == 0 and length == 28:
            version, first, second = _HEADER.unpack(stream.read(_HEADER.size))
            record = GGPKRecord(offset, length, version, (first, second))
        elif tag == b"FREE" and length >= 16:
            record = FreeRecord(offset, length, _NEXT.unpack(stream.read(8))[0])
        elif tag in (b"FILE", b"PDIR") and length >= 44:
            units = _COUNT.unpack(stream.read(4))[0]
            count = _COUNT.unpack(stream.read(4))[0] if tag == b"PDIR" else 0
            name_size = self.width * units
            remaining = offset + length - stream.tell() - 32 - name_size
            if (
                units < 1
                or remaining < 0
                or count < 0
                or (tag == b"PDIR" and remaining != _ENTRY.size * count)
            ):
                raise ParserError(f"Invalid {tag!r} header at {offset}")
            digest = int.from_bytes(stream.read(32), "big")
            text = stream.read(name_size).decode(self.encoding)
            if (
                not text.endswith("\0")
                or any(c in text[:-1] for c in "/\\\0")
                or text[:-1] in (".", "..")
            ):
                raise ParserError(f"Invalid GGPK name at {offset}")
            if tag == b"FILE":
                record = FileRecord(offset, length, self, text[:-1], digest, stream.tell())
            else:
                entries = [
                    DirectoryRecordEntry(*entry)
                    for entry in _ENTRY.iter_unpack(stream.read(remaining))
                ]
                record = DirectoryRecord(offset, length, self, text[:-1], digest, count, entries)
        else:
            raise ParserError(f"Invalid GGPK record {tag!r} at {offset}")
        self.records[offset] = record
        return record

    def _root(self, stream: ReadBuffer) -> DirectoryRecord:
        header = self.records.get(0)
        if not isinstance(header, GGPKRecord):
            raise ParserError("Read the archive first")
        for offset in header.offsets:
            if offset:
                record = self._record(stream, offset)
                if isinstance(record, DirectoryRecord):
                    return record
        raise ParserError("GGPKRecord does not contain a directory")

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
                raise ParserError("Directory entry does not point to a file or directory")
            yield entry.hash, record

    def file(self, path: str) -> FileRecord:
        """Resolve only the directories on this path and cache their headers."""
        with read_buffer(self.source) as stream:
            record: Content = self._root(stream)
            seen = set()
            for part in filter(None, path.replace("\\", "/").split("/")):
                if not isinstance(record, DirectoryRecord):
                    raise FileNotFoundError(path)
                if record.offset in seen:
                    raise ParserError("Cyclic GGPK directory")
                seen.add(record.offset)
                cached = self._children.get(record.offset)
                if cached is None:
                    exact: dict[str, Content] = {}
                    folded: dict[str, Content] = {}
                    for _, child in self._entries(stream, record):
                        exact.setdefault(child.name, child)
                        folded.setdefault(child.name.casefold(), child)
                    self._children[record.offset] = cached = (exact, folded)
                exact, folded = cached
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
            seen = set()
            while pending:
                node = pending.pop()
                directory = node.record
                if not isinstance(directory, DirectoryRecord):
                    continue
                if directory.offset in seen:
                    raise ParserError("Repeated GGPK directory")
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
            for node, _ in root._tree()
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
            with open(out_file, "w", encoding="utf-8") as stream:
                stream.write("Diff between two ggpk files\n\n")
                for header, paths in (
                    ("New files", new),
                    ("Removed files", removed),
                    ("Changed files", changed),
                ):
                    stream.write(f"\n{'=' * 80}\n{header}\n\n")
                    for path in paths:
                        stream.write(path + "\n")
        return new, removed, changed
