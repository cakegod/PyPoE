"""Select PoE 2 monster rows for native projection."""

from pypoe.wiki.native_records import NativeMonsterRows
from pypoe.wiki.poe2 import parser


class MonsterParser(NativeMonsterRows, parser.BaseParser):
    pass
