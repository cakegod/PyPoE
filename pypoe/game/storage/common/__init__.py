"""Local binary IO, parser diagnostics and game archive paths."""

from __future__ import annotations

import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import IntEnum
from io import BytesIO
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Generic, Literal, Protocol, TypeVar, overload

from pypoe.support.mixins import ReprMixin

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator

__all__ = [
    "FILE_SYSTEM_TYPES",
    "AbstractFile",
    "AbstractFileReadOnly",
    "AbstractFileSystemNode",
    "FileSource",
    "FileSystemTypes",
    "ParserError",
    "ParserWarning",
    "ReadBuffer",
    "WriteBuffer",
    "read_buffer",
]


class ParserError(Exception):
    """The input could not be decoded."""


class ParserWarning(UserWarning):
    """A recoverable problem in a game file."""


class ReadBuffer(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...
    def readline(self, size: int = -1, /) -> bytes: ...
    def seek(self, _offset: int, _whence: int = 0, /) -> int: ...

    def tell(self) -> int: ...


class WriteBuffer(Protocol):
    def write(self, data: bytes, /) -> int: ...
    def seek(self, _offset: int, _whence: int = 0, /) -> int: ...


FileSource = BytesIO | bytes | str | Path
ReadResult_co = TypeVar("ReadResult_co", covariant=True)


@contextmanager
def read_buffer(source: object) -> Generator[ReadBuffer, None, None]:
    """Close only streams owned by this read. Network access belongs to the downloader.

    Yields:
        A readable stream for the supplied source.

    Raises:
        TypeError: The source is not a path, bytes, or BytesIO.
    """
    if isinstance(source, BytesIO):
        yield source
    elif isinstance(source, bytes):
        with BytesIO(source) as stream:
            yield stream
    elif isinstance(source, (str, Path)):
        with Path(source).open("rb") as file:
            yield file
    else:
        msg = "Expected a file path, bytes or BytesIO"
        raise TypeError(msg)


class AbstractFileReadOnly(ReprMixin, Generic[ReadResult_co]):
    def _read(self, buffer: ReadBuffer, *args: object, **kwargs: object) -> ReadResult_co:
        del self, buffer, args, kwargs
        raise NotImplementedError

    def read(self, file_path_or_raw: object, *args: object, **kwargs: object) -> ReadResult_co:
        with read_buffer(file_path_or_raw) as stream:
            return self._read(stream, *args, **kwargs)


class AbstractFile(AbstractFileReadOnly[None]):
    def _write(self, buffer: WriteBuffer) -> None:
        del self, buffer
        raise NotImplementedError

    def write(self, file_path_or_raw: object) -> None:
        if isinstance(file_path_or_raw, BytesIO):
            self._write(file_path_or_raw)
        elif isinstance(file_path_or_raw, (str, Path)):
            with Path(file_path_or_raw).open("wb") as file:
                self._write(file)
        else:
            msg = "Expected a file path or a writable BytesIO"
            raise TypeError(msg)


class FileSystemTypes(IntEnum):
    ROOT = -1
    DISK = 0
    BUNDLE = 1
    GGPK = 2
    PATCH = 3


@dataclass(slots=True, eq=False)
class AbstractFileSystemNode:
    parent: AbstractFileSystemNode | None = field(repr=False)
    file_system_type: FileSystemTypes
    is_file: bool
    name: str
    children: dict[str, AbstractFileSystemNode] = field(
        default_factory=dict, init=False, repr=False
    )

    def __bytes__(self) -> bytes:
        return self.data

    def __getitem__(self, item: str) -> AbstractFileSystemNode:
        node = self
        for part in filter(None, item.replace("\\", "/").split("/")):
            child = node.children.get(part)
            if child is None:
                folded = part.casefold()
                child = next(
                    (
                        candidate
                        for candidate in node.children.values()
                        if candidate.name.casefold() == folded
                    ),
                    None,
                )
            if child is None:
                raise FileNotFoundError(f"{self.get_path()}/{item} not found")
            node = child
        return node

    @property
    def data(self) -> bytes:
        raise NotImplementedError

    @property
    def files(self) -> list[AbstractFileSystemNode]:
        return [child for child in self.children.values() if child.is_file]

    @property
    def directories(self) -> list[AbstractFileSystemNode]:
        return [child for child in self.children.values() if child.is_directory]

    @property
    def is_directory(self) -> bool:
        return not self.is_file

    def iter_tree(self) -> Iterator[tuple[AbstractFileSystemNode, int]]:
        pending: list[tuple[AbstractFileSystemNode, int]] = [(self, 0)]
        while pending:
            node, depth = pending.pop()
            yield node, depth
            pending.extend((child, depth + 1) for child in node.children.values())

    def search(
        self,
        regex: re.Pattern[str] | str,
        *,
        search_files: bool = True,
        search_directories: bool = True,
    ) -> list[AbstractFileSystemNode]:
        pattern: re.Pattern[str] = re.compile(regex)
        return [
            node
            for node, _ in self.iter_tree()
            if (search_files if node.is_file else search_directories) and pattern.search(node.name)
        ]

    def get_path(self) -> str:
        return "/".join(node.name for node in self.get_parent(make_list=True))

    @overload
    def get_parent(
        self,
        n: int = -1,
        stop_at: AbstractFileSystemNode | None = None,
        *,
        make_list: Literal[True],
    ) -> list[AbstractFileSystemNode]: ...

    @overload
    def get_parent(
        self,
        n: int = -1,
        stop_at: AbstractFileSystemNode | None = None,
        *,
        make_list: Literal[False] = False,
    ) -> AbstractFileSystemNode: ...

    def get_parent(
        self,
        n: int = -1,
        stop_at: AbstractFileSystemNode | None = None,
        *,
        make_list: bool = False,
    ) -> list[AbstractFileSystemNode] | AbstractFileSystemNode:
        """Return the requested ancestor or the path below it, excluding the ancestor.

        Returns:
            The ancestor path as a list, or the final ancestor node.
        """
        nodes: list[AbstractFileSystemNode] = []
        node = self
        while n and node.parent is not None and node is not stop_at:
            if make_list:
                nodes.append(node)
            node = node.parent
            n -= 1
        return nodes[::-1] if make_list else node

    def walk(self, function: Callable[..., None]) -> None:
        for node, depth in self.iter_tree():
            function(node=node, depth=depth)

    def _checked_extract_name(self) -> str:
        name = self.name
        windows_path = PureWindowsPath(name)
        if (
            not name
            or name in {".", ".."}
            or "/" in name
            or "\\" in name
            or any(
                (
                    Path(name).is_absolute(),
                    windows_path.is_absolute(),
                    bool(windows_path.drive),
                )
            )
        ):
            raise ValueError(f"Unsafe file system node name: {name!r}")
        return name

    def validate_extract_names(self) -> None:
        name = self._checked_extract_name()
        if name != self.name:
            raise ValueError(f"Extract name changed: {name!r}")
        for node in self.children.values():
            node.validate_extract_names()

    def extract_into(self, directory: Path) -> None:
        path = directory / self.name
        if self.is_directory:
            path.mkdir(parents=True, exist_ok=True)
            for node in self.children.values():
                node.extract_into(path)
        else:
            data = self.data
            if path.write_bytes(data) != len(data):
                raise OSError(f"Short write for {path}")

    def extract_to(self, target_directory: str) -> None:
        self.validate_extract_names()
        self.extract_into(Path(target_directory))


# Compatibility aliases for the legacy UPPER_CASE class names.
FILE_SYSTEM_TYPES = FileSystemTypes
