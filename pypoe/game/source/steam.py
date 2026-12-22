"""Match installed Steam clients against a sparse build's bundle index."""

lazy from pathlib import Path

from pypoe.game import installation
from pypoe.game.source.manifest import sha256
from pypoe.game.storage.bundle import Index


def matching_steam_client(root: Path, game: int, digest: str) -> Path | None:
    """A sparse download may use installed bundles only with its exact index.

    Returns:
        The computed value.
    """
    index = root / Index.PATH
    if not index.is_file():
        return None
    client = {1: "Path of Exile", 2: "Path of Exile 2"}[game]
    seen = {root.resolve()}
    for steam in installation.steam_roots():
        for library in installation.steam_libraries(steam):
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
