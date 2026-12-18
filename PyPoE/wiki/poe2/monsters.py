"""Build PoE2Wiki monster pages from PoE 2 records."""

from typing import ClassVar

from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, name_of, positive, present
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.monsters import MonsterPages
from PyPoE.wiki.poe2 import parser


def _scale_speed(value: object) -> object:
    if not isinstance(value, (int, float)):
        msg = f"Expected a number, got {type(value).__name__}"
        raise TypeError(msg)
    return value / 1000


class MonsterParser(MonsterPages, parser.BaseParser):
    columns: ClassVar[ColumnMap] = (
        Column("Id", "metadata_id"),
        Column("MonsterType", "monster_type_id", game_id),
        Column("Name", "name", when=bool),
        Column("Tags", "tags", joined_ids, when=bool),
        Column("GrantedEffects", "skill_ids", joined_ids, when=bool),
        Column("MonsterCategory", "category", name_of, when=present),
        Column("ObjectSize", "size", when=positive),
        *MonsterPages.stats,
        Column("AttackSpeed", "attack_speed", _scale_speed, when=positive),
    )
