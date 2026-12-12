"""Resolve configured game data at the CLI boundary."""

import re
import socket
from typing import TYPE_CHECKING

from PyPoE.cli.config import ConfigError
from PyPoE.cli.exporter.settings import get_default_config
from PyPoE.poe.path import PoEPath

if TYPE_CHECKING:
    from PyPoE.poe.game_data import GameData

__all__ = ["get_content_path", "fix_path", "open_game_data"]

_PATCH_SERVERS = {
    1: ("patch.pathofexile.com", 12995),
    2: ("patch.pathofexile2.com", 13060),
}


def _patch_url(sequel: int) -> str:
    """Read the length-prefixed UTF-16 patch URL, even across TCP packets."""
    address = _PATCH_SERVERS[sequel]
    try:
        with socket.create_connection(address, timeout=10) as connection:
            connection.sendall(bytes([1, 7]))
            with connection.makefile("rb") as response:
                header = response.read(35)
                if len(header) != 35 or not header[34]:
                    raise ConfigError(f"Invalid patch response from {address[0]}")
                length = header[34] * 2
                encoded = response.read(length)
                if len(encoded) != length:
                    raise ConfigError(f"Incomplete patch URL from {address[0]}")
                return encoded.decode("utf-16le")
    except OSError as error:
        raise ConfigError(
            f"Cannot reach {address[0]} ({error}). "
            "Set ggpk_path to a local game directory or patch URL."
        ) from error


def get_content_path(sequel=1, *, config=None, version=None):
    """Prefer a configured root, then an installed game, then the patch server."""
    if config is None:
        config = get_default_config()
    path = config.get_option("ggpk_path")
    if path:
        return path
    version = version or config.get_option("version")
    # The registry and Steam paths known to PoEPath refer to the first game.
    if sequel == 1:
        paths = PoEPath(version, config.get_option("distributor")).get_installation_paths()
        if paths:
            return paths[0]
    return _patch_url(sequel)


def open_game_data(config, *, target=None, language=None) -> "GameData":
    """Resolve the schema and data source together, once per command."""
    from PyPoE.poe.file.file_system import FileSystem
    from PyPoE.poe.file.specification import load
    from PyPoE.poe.game_data import GameData

    version = config.get_option("version")
    if target is not None:
        version = target.schema_version(version)
    schema = load(version=version)
    root = get_content_path(schema.sequel, config=config, version=version)
    return GameData(FileSystem(root), schema, language or config.get_option("language"))


def fix_path(path: str) -> str:
    path = path.replace('"', "'", 2).replace("\t", "")
    if re.search("[a-zA-Z]:.*", path) is not None:
        return path[:2] + re.sub(r":", "_", path[2:])
    else:
        return path
