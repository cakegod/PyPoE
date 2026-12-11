"""All file caches classes will inherit :class:`AbstractFileCache`.

.. warning::
    None of the abstract classes found here should be instantiated directly.

See also:

* :mod:`PyPoE.game.formats.common`
* :mod:`PyPoE.game.formats.common.keyvalues`

Documentation
===============================================================================

.. autoclass:: AbstractFileCache
    :private-members:
"""

from collections.abc import Iterable, Mapping
from io import BytesIO
from typing import Generic, TypeVar

from PyPoE.game.formats.common import AbstractFileReadOnly
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.mixins import ReprMixin

__all__ = ["AbstractFileCache"]


FileType = TypeVar("FileType", bound=AbstractFileReadOnly[object])
LookupType = TypeVar("LookupType", covariant=True)


class AbstractFileCache(ReprMixin, Generic[FileType, LookupType]):
    """
    Attributes
    ----------

    'is_unpacked' : bool

    'open_files' : dict[str, FileType]
        Dictionary of loaded file instances and their related path
    """

    FILE_TYPE: type[FileType]

    def __init__(
        self,
        path_or_file_system: str | FileSystem | None = None,
        files: Iterable[str] | None = None,
        files_shortcut: bool = True,
        instance_options: Mapping[str, object] | None = None,
        read_options: Mapping[str, object] | None = None,
    ) -> None:
        """
        Parameters
        ----------
        path_or_file_system
            The root path (i.e. relative to content.ggpk) where the files are
            stored or a :class:`PyPoE.game.storage.ggpk.GGPKFile` instance
        files
            Iterable of files that will be loaded right away
        files_shortcut
            Whether to use the shortcut function, i.e. self.__getitem__
        instance_options
            options to pass to the file's __init__ method
        read_options
            options to pass to the file instance's read method


        Raises
        ------
        TypeError
            if path_or_ggpk not specified or invalid type
        ValueError
            if a :class:`PyPoE.game.storage.ggpk.GGPKFile` was passed, but it was
            not parsed
        """

        if path_or_file_system is None:
            raise TypeError("A game path or FileSystem is required")
        if isinstance(path_or_file_system, FileSystem):
            self.file_system: FileSystem = path_or_file_system
        else:
            self.file_system: FileSystem = FileSystem(root_path=path_or_file_system)

        self.instance_options = dict(instance_options) if instance_options is not None else {}
        self.read_options = dict(read_options) if read_options is not None else {}

        self.open_files: dict[str, FileType] = {}

        read_func = self.__getitem__ if files_shortcut else self.get_file

        if files is not None:
            for file in files:
                try:
                    read_func(file)
                except Exception:
                    print("Error reading", file)
                    raise

    def __getitem__(self, item: str) -> LookupType:
        """Project a cached file to the value exposed by this cache's lookup."""
        raise NotImplementedError

    def _get_file_instance_args(
        self, file_name: str, *args: object, **kwargs: object
    ) -> dict[str, object]:
        """
        Returns a dictionary of keyword arguments to pass to the file's
        __init__ method upon initial reading.

        Parameters
        ----------
        file_name
            Name of the file


        Returns
        -------
        dict[str, object]
            Dictionary of keyword arguments
        """
        options = dict(self.instance_options)
        return options

    def _get_read_args(self, file_name: str, *args: object, **kwargs: object) -> dict[str, object]:
        """
        Returns a dictionary of keyword arguments to pass to the file's
        read method upon initial reading.

        Parameters
        ----------
        file_name :  str
            Name of the file


        Returns
        -------
        dict[str, object]
            Dictionary of keyword arguments
        """
        options = dict(self.read_options)
        options["file_path_or_raw"] = self.file_system.get_file(file_name)
        return options

    def _create_instance(self, file_name: str, *args: object, **kwargs: object) -> FileType:
        """
        Creates a new instance for the given file name

        Parameters
        ----------
        file_name :  str
            Name to the file to pass on


        Returns
        -------

            File instance
        """
        f = self.FILE_TYPE(**self._get_file_instance_args(file_name, *args, **kwargs))
        read_options = self._get_read_args(file_name, *args, **kwargs)
        source = read_options.pop("file_path_or_raw")
        if not isinstance(source, (BytesIO, bytes, str)):
            raise TypeError("Cache read options require a binary file source")
        f.read(source, **read_options)
        return f

    def get_file(self, file_name: str) -> FileType:
        """
        Returns the the specified file from the cache.

        If the file does not exist, read it from the path specified on cache
        creation, add it to the cache and then return it.

        Parameters
        ----------
        file_name :  str
            File to retrieve


        Returns
        -------
        FileType
            read file instance
        """
        if file_name not in self.open_files:
            f = self._create_instance(file_name=file_name)
            self.open_files[file_name] = f
            self._after_load(file_name, f)

        return self.open_files[file_name]

    def _after_load(self, file_name: str, file: FileType) -> None:
        """Hook for work that needs the file already in ``open_files``."""
