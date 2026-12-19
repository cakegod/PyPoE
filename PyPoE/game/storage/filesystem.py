"""Read game files by virtual path from bundles, a GGPK archive or loose files."""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import brotli
from typing_extensions import override

from PyPoE.game.storage.common import FILE_SYSTEM_TYPES, AbstractFileSystemNode, ParserError
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.ggpk import GGPKFile

if TYPE_CHECKING:
    from PyPoE.game.storage import LocalSpan

__all__ = ["FileSystem", "MissingBundleError"]


class MissingBundleError(OSError):
    """The index lists a file but its bundle is unavailable, not a lookup miss."""


@dataclass(slots=True, eq=False, repr=False)
class FileSystemNode(AbstractFileSystemNode):
    file_system: FileSystem

    @property
    @override
    def data(self) -> bytes:
        if not self.is_file:
            msg = "Only files can have their data extracted"
            raise ValueError(msg)
        return self.file_system.get_file(self.get_path())


class FileSystem:
    """Resolve indexed bundles, archived files and loose files in that order."""

    root_path: str

    def __init__(self, root_path: str, *, sparse_lookup: bool = False) -> None:
        self.directory: FileSystemNode | None = None
        self.root_path = os.fspath(root_path)
        self.ggpk: GGPKFile | None = None
        ggpk_path = str(Path(root_path) / "Content.ggpk")
        if pathlib.Path(ggpk_path).exists():
            self.ggpk = GGPKFile()
            self.ggpk.read(ggpk_path, lazy=True)

        self.index: Index | None = Index(sparse_lookup=sparse_lookup)
        try:
            self.index.read_local(self._bundle(self.index.PATH))
        except FileNotFoundError:
            self.index = None

    def _local(self, path: str) -> str:
        relative = path.replace("\\", "/")
        if relative.startswith("/") or ":" in relative or ".." in relative.split("/"):
            msg = f"Expected a relative game path: {path!r}"
            raise ValueError(msg)
        return str(Path(self.root_path) / relative)

    def _bundle(self, path: str) -> str | LocalSpan:
        return self.ggpk.file(path).local() if self.ggpk else self._local(path)

    def get_file(self, path: str) -> bytes:
        if self.index:
            try:
                fr = self.index.get_file_record(path)
            except FileNotFoundError:
                pass
            else:
                try:
                    if fr.bundle.contents is None:
                        fr.bundle.read(self._bundle(fr.bundle.ggpk_path), decompress=False)
                except FileNotFoundError as exc:
                    msg = f'Bundle "{fr.bundle.ggpk_path}" for "{path}" is missing'
                    raise MissingBundleError(msg) from exc
                return fr.get_file()

        if self.ggpk:
            try:
                return self.ggpk.file(path).extract().read()
            except FileNotFoundError:
                pass

        try:
            return pathlib.Path(self._local(path)).read_bytes()
        except FileNotFoundError:
            msg = f"Specified file '{path}' can not be found in the Index, content.ggpk or disk"
            raise FileNotFoundError(msg) from None

    def dds(self, path: str) -> bytes:
        return self.extract_dds(self._dds_target(path))

    def _dds_target(self, path: str) -> bytes:
        """Follow aliases until a raw or Brotli-compressed texture is reached.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        seen: set[str] = set()
        # A loose directory can contain distinct files differing only in case.
        while path not in seen:
            seen.add(path)
            data = self.get_file(path)
            if data[:1] != b"*":
                return data
            path = data[1:].decode("utf-8")
        msg = f"Cyclic DDS alias: {path}"
        raise ValueError(msg)

    def extract_dds(self, data: bytes) -> bytes:
        """Resolve DDS references and unpack compressed textures without converting pixels.

        Returns:
            The computed value.

        Raises:
            ParserError: Raised when the operation cannot complete.
        """
        if data[:1] == b"*":
            data = self._dds_target(data[1:].decode("utf-8"))
        if data[:4] == b"DDS ":
            return data
        size = int.from_bytes(data[:4], "little")
        dec = brotli.decompress(data[4:])
        if len(dec) != size:
            msg = "Decompressed size does not match size in the header"
            raise ParserError(msg)
        return dec

    def _add_node(
        self,
        parent: FileSystemNode,
        name: str,
        source: FILE_SYSTEM_TYPES,
        *,
        is_file: bool = False,
        merge_case: bool = False,
    ) -> FileSystemNode:
        existing = parent.children.get(name)
        if not is_file:
            if not (isinstance(existing, FileSystemNode) and existing.is_directory) and merge_case:
                existing = next(
                    (
                        child
                        for child in parent.children.values()
                        if isinstance(child, FileSystemNode)
                        and child.is_directory
                        and child.name.casefold() == name.casefold()
                    ),
                    None,
                )
            if isinstance(existing, FileSystemNode) and existing.is_directory:
                return existing
        node = FileSystemNode(
            parent=parent,
            file_system_type=source,
            is_file=is_file,
            name=name,
            file_system=self,
        )
        parent.children[name] = node
        return node

    def _add_disk(self, root: FileSystemNode) -> None:
        # Keep the actual parent for each walk. Resolving a path again can
        # attach children to the wrong sibling when names differ only by case.
        disk = {self.root_path: root}
        for path, directories, files in os.walk(self.root_path):
            parent = disk.pop(path)
            for name in directories:
                disk[str(Path(path) / name)] = self._add_node(parent, name, FILE_SYSTEM_TYPES.DISK)
            for name in files:
                node = self._add_node(parent, name, FILE_SYSTEM_TYPES.DISK, is_file=True)
                if not node.is_file:
                    msg = f"Expected file node for {name}"
                    raise ValueError(msg)

    def _add_ggpk(self, root: FileSystemNode) -> None:
        if not self.ggpk:
            return
        pending: list[tuple[AbstractFileSystemNode, FileSystemNode]] = [
            (self.ggpk.build_directory(), root)
        ]
        while pending:
            directory, parent = pending.pop()
            for child in reversed(directory.children.values()):
                node = self._add_node(
                    parent,
                    child.name,
                    FILE_SYSTEM_TYPES.GGPK,
                    is_file=child.is_file,
                )
                if child.is_directory:
                    pending.append((child, node))

    def _add_index(self, root: FileSystemNode) -> None:
        if not self.index:
            return
        # Bundle paths are lower-case; merge them into matching disk or GGPK folders.
        for record in self.index.directories.values():
            parent = root
            for name in filter(None, record.path.split("/")):
                parent = self._add_node(parent, name, FILE_SYSTEM_TYPES.BUNDLE, merge_case=True)
            for name in record.files:
                node = self._add_node(parent, name, FILE_SYSTEM_TYPES.BUNDLE, is_file=True)
                if not node.is_file:
                    msg = f"Expected file node for {name}"
                    raise ValueError(msg)

    def build_directory(self) -> FileSystemNode:
        """Merge the three sources for explicit directory walks.

        Returns:
            The computed value.
        """
        root = FileSystemNode(
            parent=None,
            file_system_type=FILE_SYSTEM_TYPES.ROOT,
            is_file=False,
            name="",
            file_system=self,
        )
        self._add_disk(root)
        self._add_ggpk(root)
        self._add_index(root)
        self.directory = root
        return root
