"""Utility functions for exporters

Utility functions for exporters.
"""

import re
import socket

from PyPoE.cli.configuration import ConfigError, ConfigKey
from PyPoE.cli.data_paths import Sequel
from PyPoE.cli.export_config import config
from PyPoE.game.constants import DISTRIBUTOR, VERSION
from PyPoE.game.installation import PoEPath

__all__ = [
    "fix_path",
    "get_content_path",
]

PATCH_SERVER_POE1 = ("patch.pathofexile.com", 12995)
PATCH_SERVER_POE2 = ("patch.pathofexile2.com", 13060)


def get_content_path(sequel: Sequel = Sequel.POE1) -> str:
    """
    Returns the path to the current content.ggpk based on the specified
    config variables for the version & distributor.

    :return: Path of the content ggpk
    :rtype: str

    :raises SetupError: if no valid path was found.
    """
    path = config.get_option(ConfigKey.GGPK_PATH)
    if not isinstance(path, str):
        raise ValueError("ggpk_path must be a filesystem path or URL")
    if path == "":
        version = config.get_option(ConfigKey.VERSION)
        distributor = config.get_option(ConfigKey.DISTRIBUTOR)
        if not isinstance(version, VERSION):
            raise ConfigError("version must be a registered game version")
        if not isinstance(distributor, DISTRIBUTOR):
            raise ConfigError("distributor must be a registered distributor")
        paths = PoEPath(version, distributor).get_installation_paths()
        if paths:
            installation = next(iter(paths))
            if not isinstance(installation, str):
                raise ValueError("installation lookup returned a non-path value")
            return installation

        host, port = PATCH_SERVER_POE1 if sequel is Sequel.POE1 else PATCH_SERVER_POE2
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect((host, port))
        s.sendall(bytes([1, 7]))
        response = s.recv(1000)
        length = response[34]
        return response[35 : 35 + length * 2].decode("utf-16le")

    else:
        return path


def fix_path(path: str) -> str:
    path = path.replace('"', "'", 2).replace("\t", "")
    if re.search("[a-zA-Z]:.*", path) is not None:
        return path[:2] + re.sub(r":", "_", path[2:])
    else:
        return path
