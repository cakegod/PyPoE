"""Reusable file caches for DAT, translation, and key-value readers."""

from collections.abc import Iterable, Mapping
from typing import Generic, TypeVar

from PyPoE.game.storage.common import AbstractFileReadOnly
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.mixins import ReprMixin

__all__ = ["AbstractFileCache"]


FileType = TypeVar("FileType", bound=AbstractFileReadOnly[object])
LookupType_co = TypeVar("LookupType_co", covariant=True)


class AbstractFileCache(ReprMixin, Generic[FileType, LookupType_co]):
    """Read each file once, then let subclasses project its cached value."""

    FILE_TYPE: type[FileType] | None = None
    file_system: FileSystem
    instance_options: dict[str, object]
    read_options: dict[str, object]

    def __init__(
        self,
        path_or_file_system: str | FileSystem | None = None,
        files: Iterable[str] | None = None,
        *,
        files_shortcut: bool = True,
        instance_options: Mapping[str, object] | None = None,
        read_options: Mapping[str, object] | None = None,
    ) -> None:
        if path_or_file_system is None:
            msg = "A game path or FileSystem is required"
            raise TypeError(msg)
        self.file_system = (
            path_or_file_system
            if isinstance(path_or_file_system, FileSystem)
            else FileSystem(root_path=path_or_file_system)
        )
        self.instance_options = dict(instance_options or {})
        self.read_options = dict(read_options or {})
        self.open_files: dict[str, FileType] = {}

        preload = self.__getitem__ if files_shortcut else self.get_file
        for name in files or ():
            try:
                loaded = preload(name)
                if loaded is None:
                    continue
            except Exception as exc:
                exc.add_note(f"While preloading {name}")
                raise

    def __getitem__(self, item: str) -> LookupType_co:
        """Project a cached file to the value exposed by this cache."""
        raise NotImplementedError

    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        """Constructor options for one file.

        Returns:
            A copy of the constructor options.
        """
        del file_name
        return self.instance_options.copy()

    def _get_read_args(self, file_name: str) -> dict[str, object]:
        """Read options for one file.

        Returns:
            A copy of the read options.
        """
        del file_name
        return self.read_options.copy()

    def _create_instance(self, file_name: str) -> FileType:
        file_type = self.FILE_TYPE
        if file_type is None:
            msg = "File cache has no FILE_TYPE"
            raise TypeError(msg)
        file = file_type(**self._get_file_instance_args(file_name))
        loaded = file.read(self.file_system.get_file(file_name), **self._get_read_args(file_name))
        if loaded is not None:
            return file
        return file

    def get_file(self, file_name: str) -> FileType:
        """Cache the file before resolving references so circular lookups terminate.

        Returns:
            The cached file instance.
        """
        if file_name not in self.open_files:
            file = self._create_instance(file_name)
            self.open_files[file_name] = file
            self._after_load(file_name, file)
        return self.open_files[file_name]

    def _after_load(self, file_name: str, file: FileType) -> None:
        """Hook for work that needs the file already in ``open_files``."""
        del file_name, file
