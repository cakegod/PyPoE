"""Local data discovery shared by the fetcher and exporters."""

import argparse
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

from PyPoE.cli.configuration import ConfigError, ConfigKey
from PyPoE.cli.export_config import config
from PyPoE.game.constants import DISTRIBUTOR, VERSION
from PyPoE.game.installation import PoEPath
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.filesystem import FileSystem

DEFAULT_CACHE_POE1 = Path(".cache/pypoe")
DEFAULT_CACHE_POE2 = Path(".cache/pypoe2")


class Sequel(IntEnum):
    """Which Path of Exile game a data source or table path belongs to."""

    POE1 = 1
    POE2 = 2


@dataclass(frozen=True, slots=True)
class PatchVersion:
    value: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", self.value):
            raise ValueError(f"Invalid patch version {self.value!r}; expected dotted numbers")

    @property
    def sort_key(self) -> tuple[int, ...]:
        return tuple(int(part) for part in self.value.split("."))

    @classmethod
    def parse(cls, value: str) -> "PatchVersion":
        try:
            return cls(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from exc


DEFAULT_BUILD = PatchVersion("1.0.0.1")


def add_data_arguments(parser: argparse.ArgumentParser, *, pin_local: bool = False) -> None:
    sources = parser if pin_local else parser.add_mutually_exclusive_group()
    sources.add_argument(
        "--data-dir", metavar="DIR", help="Read from this local game or fetched patch directory"
    )
    sources.add_argument(
        "--patch",
        type=PatchVersion.parse,
        metavar="BUILD",
        help="Select the exact build (default cache without --data-dir)"
        if pin_local
        else "Use this patch in the default cache",
    )


def _cached_roots(cache: Path, patch: PatchVersion | None) -> Iterator[Path]:
    # The current directory wins. Keep checkout-relative discovery for users
    # running a source checkout from a different directory.
    for base in dict.fromkeys((Path.cwd(), Path(__file__).resolve().parents[2])):
        root = base / cache
        if patch is not None:
            yield root / patch.value
        elif root.is_dir():
            candidates: list[tuple[tuple[int, ...], Path]] = []
            for path in root.iterdir():
                if path.is_dir() and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", path.name):
                    candidates.append((PatchVersion(path.name).sort_key, path))
            yield from (path for _, path in sorted(candidates, reverse=True))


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


def _configured_path(key: ConfigKey, *, safe: bool = True) -> str | None:
    """Return a configured path option, or ``None`` when it is not saved."""
    if not config.option.get(key):
        return None
    value = config.get_option(key, safe=safe)
    if not isinstance(value, str):
        raise ConfigError(f"{key} must be a filesystem path")
    return value


def _is_poe2_root(value: object) -> bool:
    """Prevent a legacy PoE 1 ggpk_path from being picked up by PoE 2."""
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
    version: VERSION = VERSION.DEFAULT,
) -> Path:
    if data_dir is not None:
        return _local_path(data_dir)

    cache = DEFAULT_CACHE_POE2 if poe2 else DEFAULT_CACHE_POE1
    game_flag = "" if poe2 else " --game 1"
    if patch is not None:
        for path in _cached_roots(cache, patch):
            if (path / Index.PATH).is_file():
                return path
        raise FileNotFoundError(
            f"Patch {patch.value} not found in {cache}. Run: pypoe data download {patch.value}{game_flag}"
            " (or use --data-dir DIR for a custom cache)."
        )

    if poe2:
        if env_path := os.environ.get("PYPOE2_DATA_DIR"):
            return _local_path(env_path)
        if (data_dir := _configured_path(ConfigKey.POE2_DATA_DIR, safe=False)) is not None:
            return _local_path(data_dir)
        if base_path and _is_poe2_root(base_path):
            return _local_path(base_path)
    elif (ggpk_path := _configured_path(ConfigKey.GGPK_PATH)) is not None:
        return _local_path(ggpk_path)

    for path in _cached_roots(cache, DEFAULT_BUILD if poe2 else None):
        if (path / Index.PATH).is_file() or (path / ("Data/Balance" if poe2 else "Data")).is_dir():
            return path

    if poe2:
        fallback = config.option.get(ConfigKey.GGPK_PATH)
        if isinstance(fallback, str) and _is_poe2_root(fallback):
            return _local_path(fallback)
    else:
        distributor = config.get_option(ConfigKey.DISTRIBUTOR)
        if not isinstance(distributor, DISTRIBUTOR):
            raise ConfigError("distributor must be a registered distributor")
        if paths := PoEPath(version, distributor).get_installation_paths():
            return Path(paths[0])

    game = "PoE 2" if poe2 else "PoE 1"
    build = DEFAULT_BUILD.value if poe2 else "BUILD"
    raise FileNotFoundError(
        f"No local {game} data found. Run: pypoe data download {build}{game_flag}\n"
        "Or use --data-dir DIR with a patch or game directory containing Bundles2 or extracted Data."
    )
