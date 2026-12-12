"""Read .it item definitions, used in place of .ot for items since PoE 1 patch 3.20."""

from PyPoE.game.formats.common.keyvalues import (
    AbstractKeyValueFile,
    AbstractKeyValueFileCache,
    AbstractKeyValueSection,
)
from PyPoE.support.decorators import doc

__all__ = ["ITFile", "ITFileCache"]


class BaseKeyValueSection(AbstractKeyValueSection):
    NAME = "Base"
    ORDERED_HASH_KEYS = {"tag"}


class ModsKeyValueSection(AbstractKeyValueSection):
    NAME = "Mods"
    ORDERED_HASH_KEYS = {"enable_rarity"}


class SocketsKeyValueSection(AbstractKeyValueSection):
    NAME = "Sockets"


class StatsKeyValueSection(AbstractKeyValueSection):
    NAME = "Stats"


class ImprintKeyValueSection(AbstractKeyValueSection):
    NAME = "Imprint"


@doc(append=AbstractKeyValueFile)
class ITFile(AbstractKeyValueFile):
    """
    Representation of a .it file.
    """

    SECTIONS = {
        s.NAME: s
        for s in [
            BaseKeyValueSection,
            ModsKeyValueSection,
            SocketsKeyValueSection,
            StatsKeyValueSection,
            ImprintKeyValueSection,
        ]
    }

    EXTENSION = ".it"


@doc(append=AbstractKeyValueFileCache)
class ITFileCache(AbstractKeyValueFileCache[ITFile]):
    """
    Cache for ITFile instances.
    """

    FILE_TYPE = ITFile
