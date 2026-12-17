"""Build PoE Wiki monster pages from PoE 1 records."""

from PyPoE.wiki.columns import Column, joined_ids
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.monsters import MonsterPages
from PyPoE.wiki.poe1 import parser


class MonsterParser(MonsterPages, parser.BaseParser):
    omit_converted_zero = True
    columns = (
        Column("Id", "metadata_id"),
        Column("MonsterTypesKey", "monster_type_id", game_id),
        Column("ModsKeys", "mod_ids", joined_ids),
        Column("Part1_ModsKeys", "part1_mod_ids", joined_ids),
        Column("Part2_ModsKeys", "part2_mod_ids", joined_ids),
        Column("Endgame_ModsKeys", "endgame_mod_ids", joined_ids),
        Column("TagsKeys", "tags", joined_ids),
        Column("GrantedEffectsKeys", "skill_ids", joined_ids),
        Column("Name", "name"),
        Column("ObjectSize", "size"),
        *MonsterPages.stats,
        Column("AttackSpeed", "attack_speed", lambda v: v / 1000),
    )
