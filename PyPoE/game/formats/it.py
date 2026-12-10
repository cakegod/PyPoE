"""Support for .it file format.

Starting with version 3.20.0 of the game items use .it files instead of .ot

See also:

* :mod:`PyPoE.game.formats.ot`
* :mod:`PyPoE.game.formats.otc`
* :mod:`PyPoE.game.formats.dat`

Documentation
===============================================================================

.. autoclass:: ITFile
    :exclude-members: clear, copy, default_factory, fromkeys, get, items, keys, pop, popitem, setdefault, update, values

.. autoclass:: ITFileCache
"""  # noqa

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

    SECTIONS = dict(
        (s.NAME, s)
        for s in [
            BaseKeyValueSection,
            ModsKeyValueSection,
            SocketsKeyValueSection,
            StatsKeyValueSection,
            ImprintKeyValueSection,
        ]
    )

    EXTENSION = ".it"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


@doc(append=AbstractKeyValueFileCache)
class ITFileCache(AbstractKeyValueFileCache[ITFile]):
    """
    Cache for ITFile instances.
    """

    FILE_TYPE = ITFile
