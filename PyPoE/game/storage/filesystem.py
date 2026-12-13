"""Read game files by virtual path from bundles, a GGPK archive or loose files."""

import os

import brotli

from PyPoE.game.formats.common import FILE_SYSTEM_TYPES, AbstractFileSystemNode, ParserError
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.ggpk import FileRecord as GGPKFileRecord
from PyPoE.game.storage.ggpk import GGPKFile

__all__ = ["FileSystem", "MissingBundleError"]


class MissingBundleError(OSError):
    """The index lists a file but its bundle is unavailable, not a lookup miss."""


class FileSystemNode(AbstractFileSystemNode):
    _REPR_ARGUMENTS_IGNORE = {"parent"}

    __slots__ = ["file_system", *AbstractFileSystemNode.__slots__]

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


def _ggpk_file(archive: GGPKFile, path: str) -> GGPKFileRecord:
    record = archive[path].record
    if not isinstance(record, GGPKFileRecord):
        raise FileNotFoundError(f"Not a file in Content.ggpk: {path}")
    return record


class FileSystem:
    """
    The FileSystem class is used to simplify accessing files from the game via
    a single call rather then checking disk, ggpk or bundles separately.

    Upon initialization of the class, the corresponding Index bundle and GGPK
    will be automatically read if present.

    Further decompression of bundles or reading of data will be only be done
    when the get_file method is called.
    """

    def __init__(self, root_path: str, *, sparse_lookup: bool = False) -> None:
        """
        Parameters
        ----------
        root_path
            The root game directory path (where PathOfExile.exe is located)
        """
        self.directory: FileSystemNode | None = None

        self.root_path: str = root_path
        self.ggpk: GGPKFile | None = None

        ggpk_path = os.path.join(root_path, "Content.ggpk")
        if os.path.exists(os.path.join(root_path, "Content.ggpk")):
            self.ggpk = GGPKFile()
            self.ggpk.read(ggpk_path)
            self.ggpk.directory_build()

        self.index: Index | None = Index(sparse_lookup=sparse_lookup)
        try:
            if self.ggpk:
                self.index.read(_ggpk_file(self.ggpk, self.index.PATH).extract())
            else:
                self.index.read_local(os.path.join(root_path, self.index.PATH))
        except FileNotFoundError:
            self.index = None

    def get_file(self, path: str) -> bytes:
        """
        Retrieves a file contents as binary data via the given path (relative
        to the root directory)

        Parameters
        ----------
        path
            The path relative to the root game directory (i.e. root_path)

        Returns
        -------
            The unbuffered binary file data in bytes
        """
        if self.index:
            try:
                fr = self.index.get_file_record(path)
            except FileNotFoundError:
                pass
            else:
                try:
                    if fr.bundle.contents is None:
                        if self.ggpk:
                            source = _ggpk_file(self.ggpk, fr.bundle.ggpk_path).extract()
                        else:
                            source = os.path.join(self.root_path, fr.bundle.ggpk_path)
                        fr.bundle.read(source, decompress=False)
                except FileNotFoundError as exc:
                    raise MissingBundleError(
                        f'Bundle "{fr.bundle.ggpk_path}" for "{path}" is missing'
                    ) from exc
                return fr.get_file()

        # If the file is in the index, this section can't be reached
        if self.ggpk:
            try:
                return _ggpk_file(self.ggpk, path).extract().read()
            except FileNotFoundError:
                pass

        # If no GGPK is loaded or the file isn't within the GGPK, lastly the
        # root directory is tried
        try:
            with open(os.path.join(self.root_path, path), "rb") as f:
                return f.read()
        except FileNotFoundError:
            raise FileNotFoundError(
                f"Specified file '{path}' can not be found in the Index, content.ggpk or disk"
            ) from None

    def extract_dds(self, data: bytes) -> bytes:
        """
        Attempts to extract a .dds from the given data bytes.

        .dds files in the content.ggpk may be compressed with brotli or may be
        a reference to another .dds file.

        This function will take of those kind of files accordingly and try to return
        a file instead.
        If any problems arise an error will be raised instead.

        Parameters
        ----------
        data
            The raw data to extract the dds from.

        Returns
        -------
        bytes
            the uncompressed, dereferenced .dds file data

        Raises
        -------
        ValueError
            If the file data contains a reference, but path_or_ggpk is not specified
        TypeError
            If the file data contains a reference, but path_or_ggpk is of invalid
            type (i.e. not str or GGPKFile
        ParserError
            If the uncompressed size does not match the size in the header
        brotli.error
            If whatever bytes were read were not brotli compressed
        """
        # Already a DDS file, so return it
        if data[:4] == b"DDS ":
            return data
        # Is this a reference?
        elif data[:1] == b"*":
            path = data[1:].decode()
            data = self.get_file(path)
            return self.extract_dds(data)
        else:
            size = int.from_bytes(data[:4], "little")
            dec = brotli.decompress(data[4:])
            if len(dec) != size:
                raise ParserError("Decompressed size does not match size in the header")
            return dec

    def build_directory(self) -> FileSystemNode:
        """
        Builds a joint directory from the files available on disk, in ggpk and
        in bundles.

        The directory is not required to retrieve files from the file system
        and serves more educational purposes.

        Returns
        -------
            The directory.
        """
        directory_root = FileSystemNode(
            file_system=self,
            name="",
            parent=None,
            file_system_type=FILE_SYSTEM_TYPES.ROOT,
            is_file=False,
        )

        self.directory = directory_root
        for path, directories, files in os.walk(self.root_path):
            relative = os.path.relpath(path, self.root_path)
            node = directory_root if relative == os.curdir else directory_root[relative]
            params = {
                "file_system": self,
                "parent": node,
                "file_system_type": FILE_SYSTEM_TYPES.DISK,
            }
            for name in directories:
                node.children[name] = FileSystemNode(name=name, is_file=False, **params)
            for name in files:
                node.children[name] = FileSystemNode(name=name, is_file=True, **params)

        ggpk_directory = self.ggpk.directory if self.ggpk is not None else None
        if ggpk_directory is not None:

            def add_to_directory(node: AbstractFileSystemNode, depth: int) -> None:
                # Return at depth 0? Root object

                if node.parent:
                    root = directory_root[node.parent.get_path()]
                else:
                    root = directory_root

                root.children[node.name] = FileSystemNode(
                    file_system=self,
                    name=node.name,
                    file_system_type=FILE_SYSTEM_TYPES.GGPK,
                    is_file=node.is_file,
                    parent=root,
                )

            ggpk_directory.walk(function=add_to_directory)

        if self.index is None:
            return directory_root
        for dir_record in self.index.directories.values():
            parent: AbstractFileSystemNode = directory_root
            for directory in dir_record.path.split("/"):
                try:
                    parent = parent.children[directory]
                except KeyError:
                    node = FileSystemNode(
                        file_system=self,
                        name=directory,
                        file_system_type=FILE_SYSTEM_TYPES.BUNDLE,
                        is_file=False,
                        parent=parent,
                    )
                    parent.children[directory] = node
                    parent = node

            for file_name in dir_record.files:
                node = FileSystemNode(
                    file_system=self,
                    name=file_name,
                    file_system_type=FILE_SYSTEM_TYPES.BUNDLE,
                    is_file=True,
                    parent=parent,
                )
                parent.children[file_name] = node

        return directory_root
