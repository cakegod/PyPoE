"""Local data discovery shared by the fetcher and exporters."""

import os
import re
from collections.abc import Iterator
from pathlib import Path

from PyPoE import DIR
from PyPoE.game.constants import DISTRIBUTOR
from PyPoE.game.installation import poe1_installation
from PyPoE.game.source.builds import (
    DEFAULT_BUILD,
    DEFAULT_BUILD_POE1,
    DEFAULT_CACHE_POE1,
    DEFAULT_CACHE_POE2,
    PatchVersion,
)
from PyPoE.support.settings import Settings, config


def _cached_roots(cache: Path, patch: PatchVersion | None) -> Iterator[Path]:
    # The current directory wins. Keep checkout-relative discovery for users
    # running a source checkout from a different directory.
    for base in dict.fromkeys((Path.cwd(), Path(DIR).parent)):
        root = base / cache
        if patch is not None:
            yield root / patch.value
        elif root.is_dir():
            candidates: list[tuple[tuple[int, ...], Path]] = []
            for path in root.iterdir():
                if path.is_dir() and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", path.name):
                    candidates.append((PatchVersion(path.name).sort_key, path))
            yield from (path for _, path in sorted(candidates, reverse=True))


def cached_roots(*, poe2: bool) -> tuple[Path, ...]:
    """List local versioned folders, newest first, keeping cwd precedence on ties."""
    cache = DEFAULT_CACHE_POE2 if poe2 else DEFAULT_CACHE_POE1
    return tuple(
        sorted(
            _cached_roots(cache, None), key=lambda p: PatchVersion(p.name).sort_key, reverse=True
        )
    )


def _local_path(value: str) -> Path:
    if "://" in value:
        raise ValueError(f"Data must be local, not {value!r}. Fetch a patch or use --data-dir DIR.")
    path = Path(value).expanduser().absolute()
    if not path.is_dir():
        raise FileNotFoundError(
            f"Data directory does not exist: {path}. Use --data-dir DIR to override it."
        )
    if path.name.casefold() == "bundles2" and (path / "_.index.bin").is_file():
        return path.parent
    return path


def _is_poe2_root(value: object) -> bool:
    """Prevent a legacy PoE 1 ggpk_path from being picked up by PoE 2."""
    from PyPoE.game.storage.bundle import Index
    from PyPoE.game.storage.filesystem import FileSystem

    if not isinstance(value, str) or not value or "://" in value:
        return False
    path = Path(value).expanduser()
    if (path / "Data" / "Balance").is_dir():
        return True
    if not ((path / Index.PATH).is_file() or (path / "Content.ggpk").is_file()):
        return False
    index = FileSystem(str(path)).index
    if index is None:
        return False
    try:
        index.get_file_record("Data/Balance/BaseItemTypes.datc64")
    except FileNotFoundError:
        return False
    return True


def resolve_data_root(
    *,
    poe2: bool,
    data_dir: str | None = None,
    patch: PatchVersion | None = None,
    base_path: str | None = None,
    settings: Settings = config,
) -> Path:
    from PyPoE.game.storage.bundle import Index

    if data_dir is not None:
        if not poe2 and patch:
            raise ValueError(
                "For PoE 1, use --patch for a cached build or --data-dir for local files."
            )
        return _local_path(data_dir)

    cache = DEFAULT_CACHE_POE2 if poe2 else DEFAULT_CACHE_POE1
    game_flag = "" if poe2 else " --game 1"

    def has_data(path: Path) -> bool:
        return (path / Index.PATH).is_file() or (
            path / ("Data/Balance" if poe2 else "Data")
        ).is_dir()

    if patch is not None:
        for path in _cached_roots(cache, patch):
            if has_data(path):
                # PoE 2 validates the build when choosing its schema. PoE 1 has one layout.
                if not poe2:
                    from PyPoE.game.source.manifest import checked_manifest

                    checked_manifest(path, patch)
                return path
        raise FileNotFoundError(
            f"Patch {patch.value} not found in {cache}. Run: pypoe build download --patch {patch.value}{game_flag}"
            " (or use --data-dir DIR for a custom cache)."
        )

    if poe2:
        if env_path := os.environ.get("PYPOE2_DATA_DIR"):
            return _local_path(env_path)
        if data_dir := settings.get("poe2_data_dir"):
            return _local_path(data_dir)
        if base_path and _is_poe2_root(base_path):
            return _local_path(base_path)
    elif ggpk_path := settings.get("ggpk_path"):
        return _local_path(ggpk_path)

    for path in _cached_roots(cache, DEFAULT_BUILD if poe2 else None):
        if has_data(path):
            return path

    if poe2:
        fallback = settings.option.get("ggpk_path")
        if isinstance(fallback, str) and _is_poe2_root(fallback):
            return _local_path(fallback)
    else:
        distributor = DISTRIBUTOR[settings.get("distributor")]
        if folder := poe1_installation(distributor):
            return folder

    game = "PoE 2" if poe2 else "PoE 1"
    build = DEFAULT_BUILD.value if poe2 else DEFAULT_BUILD_POE1.value
    raise FileNotFoundError(
        f"No local {game} data found. Run: pypoe build download --patch {build}{game_flag}\n"
        "Or use --data-dir DIR with a patch or game directory containing Bundles2 or extracted Data."
    )
