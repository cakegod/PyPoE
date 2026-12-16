"""Read .it item definitions, used in place of .ot for items since PoE 1 patch 3.20."""

from PyPoE.game.formats.common.keyvalues import KeyValueCache, KeyValueFile


class ITFile(KeyValueFile):
    EXTENSION = ".it"


class ITFileCache(KeyValueCache[ITFile]):
    FILE_TYPE = ITFile
