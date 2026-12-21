"""Local data discovery shared by the fetcher and exporters."""

import os
import re
from pathlib import Path
from typing import cast
lazy from collections.abc import Iterator

from pypoe import DIR
from pypoe.game.constants import DISTRIBUTOR
from pypoe.game.installation import poe1_installation
from pypoe.game.source.builds import (
    DEFAULT_BUILD,
    DEFAULT_BUILD_POE1,
    DEFAULT_CACHE_POE1,
    DEFAULT_CACHE_POE2,
    PatchVersion,
)
from pypoe.support.settings import Settings, config


def _cached_roots(cache: Path, patch: PatchVersion | None) -> Iterator[Path]:
    # The current directory wins. Keep checkout-relative discovery for users
    # running a source checkout from a different directory.
    for base in dict.fromkeys((Path.cwd(), Path(DIR).parent)):
        root = base / cache
        if patch is not None:
            yield root / patch.value
        elif root.is_dir():
            candidates: list[tuple[tuple[int, ...], Path]] = [
                (PatchVersion(path.name).sort_key, path)
                for path in root.iterdir()
                if bool(path.is_dir() and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", path.name))
            ]
            yield from (path for _, path in sorted(candidates, reverse=True))


def cached_roots(*, poe2: bool) -> tuple[Path, ...]:
    """List local versioned folders, newest first, keeping cwd precedence on ties.

    Returns:
        The computed value.
    """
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
    """Prevent a legacy PoE 1 ggpk_path from being picked up by PoE 2.

    Returns:
        The computed value.
    """
    from pypoe.game.storage.bundle import Index
    from pypoe.game.storage.filesystem import FileSystem

    if not isinstance(value, str) or not bool(value) or "://" in value:
        return False
    path = Path(value).expanduser()
    if (path / "Data" / "Balance").is_dir():
        return True
    if not ((path / Index.PATH).is_file() or (path / "Content.ggpk").is_file()):
        return False
    index = FileSystem(str(path), sparse_lookup=True).index
    if index is None:
        return False
    try:
        record = index.get_file_record("Data/Balance/BaseItemTypes.datc64")
    except FileNotFoundError:
        return False
    return record.file_size >= 0


def _configured_root(*, poe2: bool, base_path: str | None, settings: Settings) -> Path | None:
    if poe2:
        if bool(env_path := os.environ.get("PYPOE2_DATA_DIR")):
            return _local_path(env_path)
        if bool(configured := settings.get("poe2_data_dir")):
            return _local_path(configured)
        if bool(base_path) and _is_poe2_root(base_path):
            return _local_path(base_path)
        return None
    if (bool(ggpk_path := settings.get("ggpk_path"))) and not _is_poe2_root(ggpk_path):
        return _local_path(ggpk_path)
    return None


def _find_cached_root(cache: Path, patch: PatchVersion | None, *, poe2: bool) -> Path | None:
    from pypoe.game.storage.bundle import Index

    for path in _cached_roots(cache, patch):
        if (path / Index.PATH).is_file() or (path / ("Data/Balance" if poe2 else "Data")).is_dir():
            # PoE 2 validates the build when choosing its schema. PoE 1 has one layout.
            if patch is not None and not poe2:
                from pypoe.game.source.manifest import checked_manifest

                manifest = checked_manifest(path, patch)
                if manifest is not None and manifest.patch != patch:
                    raise ValueError(f"Patch mismatch for {path}")
            return path
    return None


def _fallback_root(*, poe2: bool, settings: Settings) -> Path | None:
    if poe2:
        fallback = settings.option.get("ggpk_path")
        if isinstance(fallback, str) and _is_poe2_root(fallback):
            return _local_path(fallback)
        return None
    distributor = cast("DISTRIBUTOR", DISTRIBUTOR[settings.get("distributor")])
    return poe1_installation(distributor)


def resolve_data_root(
    *,
    poe2: bool,
    data_dir: str | None = None,
    patch: PatchVersion | None = None,
    base_path: str | None = None,
    settings: Settings = config,
) -> Path:
    if data_dir is not None:
        if bool(not poe2 and patch):
            raise ValueError(
                "For PoE 1, use --patch for a cached build or --data-dir for local files."
            )
        return _local_path(data_dir)

    cache = DEFAULT_CACHE_POE2 if poe2 else DEFAULT_CACHE_POE1
    game_flag = "" if poe2 else " --game 1"
    cached_patch = patch
    if patch is None:
        if bool(configured := _configured_root(poe2=poe2, base_path=base_path, settings=settings)):
            return configured
        cached_patch = DEFAULT_BUILD if poe2 else None

    found = _find_cached_root(cache, cached_patch, poe2=poe2)
    if found is not None:
        return found
    if patch is not None:
        msg = (
            f"Patch {patch.value} not found in {cache}. Run: pypoe build download --patch {patch.value}{game_flag}"
            " (or use --data-dir DIR for a custom cache)."
        )
        raise FileNotFoundError(msg)
    if bool(fallback := _fallback_root(poe2=poe2, settings=settings)):
        return fallback
    game = "PoE 2" if poe2 else "PoE 1"
    build = DEFAULT_BUILD.value if poe2 else DEFAULT_BUILD_POE1.value
    msg = (
        f"No local {game} data found. Run: pypoe build download --patch {build}{game_flag}\n"
        "Or use --data-dir DIR with a patch or game directory containing Bundles2 or extracted Data."
    )
    raise FileNotFoundError(msg)
