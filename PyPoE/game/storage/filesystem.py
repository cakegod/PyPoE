"""Read game files by virtual path from bundles, a GGPK archive or loose files."""

import os

import brotli

from PyPoE.game.formats.common import FILE_SYSTEM_TYPES, AbstractFileSystemNode, ParserError
from PyPoE.game.storage import LocalSpan
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.ggpk import GGPKFile

__all__ = ["FileSystem", "MissingBundleError"]


class MissingBundleError(OSError):
    """The index lists a file but its bundle is unavailable, not a lookup miss."""


class FileSystemNode(AbstractFileSystemNode):
    _REPR_ARGUMENTS_IGNORE = {"parent"}

    __slots__ = ("file_system", "_name")

    def __init__(
        self,
        *args,
        parent: AbstractFileSystemNode | None,
        file_system_type: FILE_SYSTEM_TYPES,
        is_file: bool,
        file_system: "FileSystem",
        name: str,
        **kwargs,
    ) -> None:
        super().__init__(
            *args, parent=parent, file_system_type=file_system_type, is_file=is_file, **kwargs
        )

        self.file_system: FileSystem = file_system
        self._name: str = name

    @property
    def data(self) -> bytes:
        if self.is_file:
            return self.file_system.get_file(self.get_path())
        else:
            raise ValueError

    @property
    def name(self) -> str:
        return self._name


class FileSystem:
    """Resolve indexed bundles, archived files and loose files in that order."""

    def __init__(self, root_path: str, *, sparse_lookup: bool = False) -> None:
        self.directory: FileSystemNode | None = None
        self.root_path = root_path
        self.ggpk: GGPKFile | None = None
        ggpk_path = os.path.join(root_path, "Content.ggpk")
        if os.path.exists(ggpk_path):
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
            raise ValueError(f"Expected a relative game path: {path!r}")
        return os.path.join(self.root_path, relative)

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
                    raise MissingBundleError(
                        f'Bundle "{fr.bundle.ggpk_path}" for "{path}" is missing'
                    ) from exc
                return fr.get_file()

        if self.ggpk:
            try:
                return self.ggpk.file(path).extract().read()
            except FileNotFoundError:
                pass

        try:
            with open(self._local(path), "rb") as f:
                return f.read()
        except FileNotFoundError:
            raise FileNotFoundError(
                f"Specified file '{path}' can not be found in the Index, content.ggpk or disk"
            ) from None

    def dds(self, path: str) -> bytes:
        return self.extract_dds(self._dds_target(path))

    def _dds_target(self, path: str) -> bytes:
        """Follow aliases until a raw or Brotli-compressed texture is reached."""
        seen = set()
        # A loose directory can contain distinct files differing only in case.
        while path not in seen:
            seen.add(path)
            data = self.get_file(path)
            if data[:1] != b"*":
                return data
            path = data[1:].decode("utf-8")
        raise ValueError(f"Cyclic DDS alias: {path}")

    def extract_dds(self, data: bytes) -> bytes:
        """Resolve DDS references and unpack compressed textures without converting pixels."""
        if data[:1] == b"*":
            data = self._dds_target(data[1:].decode("utf-8"))
        if data[:4] == b"DDS ":
            return data
        size = int.from_bytes(data[:4], "little")
        dec = brotli.decompress(data[4:])
        if len(dec) != size:
            raise ParserError("Decompressed size does not match size in the header")
        return dec

    def build_directory(self) -> FileSystemNode:
        """Merge the three sources for explicit directory walks."""
        directory_root = FileSystemNode(
            file_system=self,
            name="",
            parent=None,
            file_system_type=FILE_SYSTEM_TYPES.ROOT,
            is_file=False,
        )

        self.directory = directory_root

        def add(
            parent: AbstractFileSystemNode,
            name: str,
            source: FILE_SYSTEM_TYPES,
            *,
            is_file: bool = False,
        ) -> FileSystemNode:
            existing = parent.children.get(name)
            if not is_file and isinstance(existing, FileSystemNode) and existing.is_directory:
                return existing
            node = FileSystemNode(
                file_system=self, name=name, parent=parent, file_system_type=source, is_file=is_file
            )
            parent.children[name] = node
            return node

        for path, directories, files in os.walk(self.root_path):
            relative = os.path.relpath(path, self.root_path)
            node = directory_root if relative == os.curdir else directory_root[relative]
            for name in directories:
                add(node, name, FILE_SYSTEM_TYPES.DISK)
            for name in files:
                add(node, name, FILE_SYSTEM_TYPES.DISK, is_file=True)

        if self.ggpk:
            for node, depth in self.ggpk.build_directory()._tree():
                if depth and node.parent:
                    parent = directory_root[node.parent.get_path()]
                    add(parent, node.name, FILE_SYSTEM_TYPES.GGPK, is_file=node.is_file)

        if self.index is None:
            return directory_root
        for dir_record in self.index.directories.values():
            parent: AbstractFileSystemNode = directory_root
            for directory in filter(None, dir_record.path.split("/")):
                parent = add(parent, directory, FILE_SYSTEM_TYPES.BUNDLE)

            for file_name in dir_record.files:
                add(parent, file_name, FILE_SYSTEM_TYPES.BUNDLE, is_file=True)

        return directory_root
