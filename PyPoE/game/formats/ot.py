"""Read object templates (.ot) and their inherited settings.

Interpret each section in the context of the referring game record. Client
settings may also come from a companion .otc file.
"""

from PyPoE.game.formats.common.keyvalues import KeyValueCache, KeyValueFile


class OTFile(KeyValueFile):
    EXTENSION = ".ot"


class OTFileCache(KeyValueCache[OTFile]):
    FILE_TYPE = OTFile
