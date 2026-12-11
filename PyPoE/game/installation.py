"""Utilities for retrieving Path of Exile related paths.

Documentation
===============================================================================

.. autoclass:: PoEPath
    :special-members: __init__
"""

import os
import sys

try:
    import winreg
except ImportError:
    winreg = None

from PyPoE.game import constants

__all__ = ["PoEPath"]


class PoEPathList(list["PoEPathValue"]):
    """
    Special list object to make managing list objects easier.

    Only PoEPathValue objects are appended by PoEPath, but it can be otherwise
    used just like a regular list.
    It addition it performs existence checks on the items added by default.
    """

    def __init__(self, only_existing: bool = True) -> None:
        super().__init__()
        self._only_existing = only_existing

    def add(
        self,
        path: str | None,
        version: constants.VERSION,
        distributor: constants.DISTRIBUTOR,
    ) -> None:
        """
        Adds the given installation path, tagged with its version and distributor.

        Parameters
        ----------
        path : str or None
            Path to the base path of exile folder; None is ignored
        version : VERSION
            Combination of PoEPath VERSION
        distributor : DISTRIBUTOR
            Combination of PoEPath DISTRIBUTOR values
        """
        if path is None:
            return

        # Will fix wrong slashes in registry
        path = os.path.realpath(path)

        if self._only_existing and not os.path.exists(path):
            return

        self.append(PoEPathValue(path, version, distributor))


class PoEPathValue(str):
    path: str
    version: constants.VERSION
    distributor: constants.DISTRIBUTOR

    def __new__(
        cls,
        path: str,
        version: constants.VERSION,
        distributor: constants.DISTRIBUTOR,
    ) -> "PoEPathValue":
        """

        Parameters
        ----------
        path : str
            Path to the base path of exile folder
        version : VERSION
            Combination of PoEPath VERSION
        distributor : DISTRIBUTOR
            Combination of PoEPath DISTRIBUTOR values
        """
        value = super().__new__(cls, path)
        value.path = path
        value.version = version
        value.distributor = distributor

        return value


class PoEPath:
    """
    Class for retrieving default paths related to path of exile.

    .. warning::
        Currently this only works on the Windows platform, as there is no
        official Path of Exile client on Linux.
    """

    def __init__(
        self,
        version: constants.VERSION = constants.VERSION.DEFAULT,
        distributor: constants.DISTRIBUTOR = constants.DISTRIBUTOR.DEFAULT,
    ) -> None:
        """
        Change the version or distributor if you only watch to search for
        specific installations.

        Parameters
        ----------
        version : VERSION
            Combination of :class:`PyPoE.game.constants.VERSION` constants
        distributor : DISTRIBUTOR
            Combination of :class:`PyPoE.game.constants.DISTRIBUTOR` constants
        """
        self.version = version
        self.distributor = distributor

    def _get_winreg_path(self, regpath: str, regkey: str, user: bool = True) -> str | None:
        if sys.platform != "win32" or winreg is None:
            # The registry only exists on Windows, so there is nothing to find.
            return None

        if user:
            key = winreg.HKEY_CURRENT_USER
        else:
            key = winreg.HKEY_LOCAL_MACHINE

        try:
            obj = winreg.OpenKey(key, regpath)
            path: str = winreg.QueryValueEx(obj, regkey)[0]
            obj.Close()
        # missing key raises FileNotFoundError
        except FileNotFoundError:
            return None
        return path

    def get_installation_paths(self, only_existing: bool = True) -> PoEPathList:
        """
        Returns a PoEPathList instance containing PoEPathValues depending on
        the version and distributor values set on class construction.

        Parameters
        ----------
        only_existing : bool
            If True, only existing directory will be returned.

        Returns
        -------
        PoEPathList
            returns a PoEPathList containing PoEPathValues
        """
        paths = PoEPathList(only_existing)

        # Currently PoE only runs on windows
        if sys.platform != "win32":
            return paths

        # TODO: Possibly find a way to reduce this spaghetti like code
        if self.distributor & constants.DISTRIBUTOR.GGG:
            registrations: tuple[tuple[str, constants.VERSION], ...] = (
                (r"Software\GrindingGearGames\Path of Exile", constants.VERSION.STABLE),
                (r"Software\GrindingGearGames\Path of Exile - beta", constants.VERSION.BETA),
                (r"Software\GrindingGearGames\Path of Exile - Alpha", constants.VERSION.ALPHA),
            )
            for regpath, version in registrations:
                if self.version & version:
                    basepath = self._get_winreg_path(regpath, "InstallLocation")
                    paths.add(basepath, version, constants.DISTRIBUTOR.GGG)

        if self.distributor & constants.DISTRIBUTOR.STEAM:
            basepath = self._get_winreg_path(r"Software\Valve\Steam", "SteamPath")
            # Steam does have a beta, but it is installed into the same directory
            # AFAIK, there is no safe way to determine which is installed
            # unless we hook into steam
            if basepath and self.version ^ constants.VERSION.ALL:
                # Steam Common folder
                basepath = os.path.join(basepath, "SteamApps", "common")
                # Seems to be both beta, and live folder
                basepath = os.path.join(basepath, "Path of Exile")
                paths.add(basepath, constants.VERSION.ALL, constants.DISTRIBUTOR.STEAM)

        if self.distributor & constants.DISTRIBUTOR.GARENA:
            if self.version & constants.VERSION.STABLE:
                basepath = self._get_winreg_path(
                    r"SOFTWARE\Wow6432Node\Garena\PoE", "Path", user=False
                )
                paths.add(basepath, constants.VERSION.STABLE, constants.DISTRIBUTOR.GARENA)

        return paths
