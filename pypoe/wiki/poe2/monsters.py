"""Build PoE2Wiki monster pages from PoE 2 records."""

from typing import ClassVar

from pypoe.wiki.columns import Column, ColumnMap, joined_ids, name_of, positive, present
from pypoe.wiki.game_id import game_id
from pypoe.wiki.monsters import MonsterPages
from pypoe.wiki.poe2 import parser


def _scale_speed(value: object) -> object:
    if not isinstance(value, (int, float)):
        raise TypeError(f"Expected a number, got {type(value).__name__}")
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
