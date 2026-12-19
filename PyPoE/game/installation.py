"""Locate local game installations and matching artwork bundles."""

import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import cast

from PyPoE.game.constants import DISTRIBUTOR


def _registry(key: str, name: str, *, machine: bool = False) -> Path | None:
    if sys.platform != "win32":
        return None

    import winreg

    hive = winreg.HKEY_LOCAL_MACHINE if machine else winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(hive, key) as handle:
            value = cast("object", winreg.QueryValueEx(handle, name)[0])
    except OSError:
        return None
    return Path(value) if isinstance(value, str) and value else None


def _steam_roots() -> Iterator[Path]:
    if sys.platform == "win32":
        if path := _registry(r"Software\Valve\Steam", "SteamPath"):
            yield path
    elif sys.platform == "darwin":
        yield Path.home() / "Library/Application Support/Steam"
    else:
        yield Path.home() / ".local/share/Steam"
        yield Path.home() / ".steam/steam"
        yield Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam"


def _steam_libraries(root: Path) -> Iterator[Path]:
    yield root
    try:
        folders = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return
    paths = cast("list[str]", re.findall(r'^\s*"path"\s+"([^"]+)"', folders, re.MULTILINE))
    for path in paths:
        yield Path(path.replace("\\\\", "\\"))


def _candidates(distributor: DISTRIBUTOR) -> Iterator[Path]:
    if distributor & DISTRIBUTOR.GGG and (
        path := _registry(r"Software\GrindingGearGames\Path of Exile", "InstallLocation")
    ):
        yield path
    if distributor & DISTRIBUTOR.STEAM:
        for root in _steam_roots():
            for library in _steam_libraries(root):
                yield library / "steamapps/common/Path of Exile"
    if distributor & DISTRIBUTOR.GARENA and (
        path := _registry(r"SOFTWARE\Wow6432Node\Garena\PoE", "Path", machine=True)
    ):
        yield path


def poe1_installation(distributor: DISTRIBUTOR = DISTRIBUTOR.DEFAULT) -> Path | None:
    """Skip stale registry entries and empty Steam folders.

    Returns:
        The computed value.
    """
    from PyPoE.game.storage.bundle import Index

    for folder in _candidates(distributor):
        if (folder / Index.PATH).is_file() or (folder / "Content.ggpk").is_file():
            return folder
    return None


def matching_steam_client(root: Path, game: int, digest: str) -> Path | None:
    """A sparse download may use installed bundles only with its exact index.

    Returns:
        The computed value.
    """
    from PyPoE.game.source.manifest import sha256
    from PyPoE.game.storage.bundle import Index

    index = root / Index.PATH
    if not index.is_file():
        return None
    client = {1: "Path of Exile", 2: "Path of Exile 2"}[game]
    seen = {root.resolve()}
    for steam in _steam_roots():
        for library in _steam_libraries(steam):
            folder = library / "steamapps/common" / client
            try:
                candidate = folder / Index.PATH
                if folder.resolve() in seen or not candidate.is_file():
                    continue
                seen.add(folder.resolve())
                if candidate.stat().st_size == index.stat().st_size and sha256(candidate) == digest:
                    return folder
            except OSError:
                continue
    return None
