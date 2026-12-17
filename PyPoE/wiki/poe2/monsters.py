"""Build PoE2Wiki monster pages from PoE 2 records."""

from PyPoE.wiki.columns import Column, joined_ids, name_of, positive, present
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.monsters import MonsterPages
from PyPoE.wiki.poe2 import parser


class MonsterParser(MonsterPages, parser.BaseParser):
    game = 2
    columns = (
        Column("Id", "metadata_id"),
        Column("MonsterType", "monster_type_id", game_id),
        Column("Name", "name", when=bool),
        Column("Tags", "tags", joined_ids, when=bool),
        Column("GrantedEffects", "skill_ids", joined_ids, when=bool),
        Column("MonsterCategory", "category", name_of, when=present),
        Column("ObjectSize", "size", when=positive),
        *MonsterPages.stats,
        Column("AttackSpeed", "attack_speed", lambda v: v / 1000, when=positive),
    )
