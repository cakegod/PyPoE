"""Read object templates (.ot) and their inherited settings.

Interpret each section in the context of the referring game record. Client
settings may also come from a companion .otc file.
"""

from PyPoE.game.formats.common.keyvalues import (
    AbstractKeyValueFile,
    AbstractKeyValueFileCache,
    AbstractKeyValueSection,
)
from PyPoE.support.decorators import doc

__all__ = ["OTFile", "OTFileCache"]


class ActionKeyValueSection(AbstractKeyValueSection):
    NAME = "Actor"


class AnimatedKeyValueSection(AbstractKeyValueSection):
    NAME = "Animated"


class BaseKeyValueSection(AbstractKeyValueSection):
    NAME = "Base"
    ORDERED_HASH_KEYS = {"tag"}


class ModsKeyValueSection(AbstractKeyValueSection):
    NAME = "Mods"
    ORDERED_HASH_KEYS = {"enable_rarity"}


class PathfindingKeyValueSection(AbstractKeyValueSection):
    NAME = "Pathfinding"


class PositionedKeyValueSection(AbstractKeyValueSection):
    NAME = "Positioned"


class SocketsKeyValueSection(AbstractKeyValueSection):
    NAME = "Sockets"


class StatsKeyValueSection(AbstractKeyValueSection):
    NAME = "Stats"


@doc(append=AbstractKeyValueFile)
class OTFile(AbstractKeyValueFile):
    """
    Representation of a .ot file.
    """

    SECTIONS = {
        s.NAME: s
        for s in [
            ActionKeyValueSection,
            AnimatedKeyValueSection,
            BaseKeyValueSection,
            ModsKeyValueSection,
            PathfindingKeyValueSection,
            PositionedKeyValueSection,
            SocketsKeyValueSection,
            StatsKeyValueSection,
        ]
    }

    EXTENSION = ".ot"


@doc(append=AbstractKeyValueFileCache)
class OTFileCache(AbstractKeyValueFileCache[OTFile]):
    """
    Cache for OTFile instances.
    """

    FILE_TYPE = OTFile
