"""Build PoE Wiki monster pages from PoE 1 records."""

from typing import ClassVar

from pypoe.wiki.columns import Column, ColumnMap, joined_ids
from pypoe.wiki.game_id import game_id
from pypoe.wiki.monsters import MonsterPages
from pypoe.wiki.poe1 import parser


def _format_attack_speed(value: object) -> object:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value / 1000
    return value


class MonsterParser(MonsterPages, parser.BaseParser):
    omit_converted_zero: ClassVar[bool] = True
    columns: ClassVar[ColumnMap] = (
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
        Column("AttackSpeed", "attack_speed", _format_attack_speed),
    )
