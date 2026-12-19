"""PoE 1 passive skill builders."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, TypeGuard, cast

from typing_extensions import override

from PyPoE.game.constants import poe1 as constants
from PyPoE.wiki.columns import Column, ColumnMap, copied, name_of, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.passives import (
    IDENTITY,
    REMINDERS,
    AlternatePassives,
    PassiveBuilder,
    buff_ids,
    get_translation_file,
)
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.parser import row_field
from PyPoE.wiki.selection import add_tree_links, normalize

if TYPE_CHECKING:
    from collections.abc import Iterable

    from PyPoE.wiki.selection import Row

_STAT_PAIR_SIZE = 2


def _stat_value(value: object) -> TypeGuard[int | tuple[int, int]]:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if not isinstance(value, tuple):
        return False
    items = cast("tuple[object, ...]", value)
    return len(items) == _STAT_PAIR_SIZE and isinstance(items[0], int) and isinstance(items[1], int)


def _numeric_values(raw_values: Iterable[object]) -> list[int | tuple[int, int]]:
    return [value for value in raw_values if _stat_value(value)]


def _int_value(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    msg = f"Expected an integer, got {type(value).__name__}"
    raise TypeError(msg)


class PassiveSkillParser(PassiveBuilder, parser.BaseParser):
    _exclude_prefixes: tuple[str, ...] = ("royale",)
    _proxy_column: str | None = "IsProxyPassive"
    _stat_limit: int | None = 5
    _COPY_KEYS: ClassVar[ColumnMap] = (
        *IDENTITY,
        REMINDERS,
        buff_ids(parser.BaseParser.schema),
        Column("SkillPointsGranted", "skill_points", when=positive),
        Column("AscendancyKey", "ascendancy_class", name_of, when=bool),
        *copied("IsKeystone", "IsNotable", "IsMultipleChoiceOption", "IsMultipleChoice", when=bool),
        Column("IsJustIcon", "is_icon_only", when=bool),
        *copied("IsJewelSocket", "IsAscendancyStartingNode", "IsAnointmentOnly", when=bool),
        # Used for cluster jewel nodes and bloodline ascendancy nodes
        Column("IsExpansion", "is_expansion", when=bool),
        Column("MasteryGroup", "mastery", game_id, when=bool),
        Column("HasHardmodeAlternate", "has_ruthless_alternate", when=bool),
        Column("NameHardmode", "name_ruthless", when=bool),
        Column("SkillPointsGrantedHardmode", "skill_points_ruthless", when=positive),
        Column("IsAtlasWormhole", "is_atlas_wormhole", when=bool),
        Column("DescendancyKey", "descendancy_class", name_of, when=bool),
        Column("BrequelSubTree", "genesis_branch", game_id, when=bool),
        Column("IsBrequelStartingNode", "is_genesis_starting_node", when=bool),
        Column("IsBrequelWomb", "is_genesis_womb", when=bool),
    )

    def _write_stats(self, passive: Row, fields: dict[str, object]) -> None:
        for prefix, suffix in (("", ""), ("ruthless_", "Hardmode")):
            stats, raw_values = self._stat_slots(passive, fields, prefix, suffix)
            text = self._stat_text(
                stats, _numeric_values(raw_values), get_translation_file(game_id(passive))
            )
            if text := self._buffs(passive, fields, len(stats) + 1, prefix, text):
                fields[prefix + "stat_text"] = text

    @override
    def _infobox(self, passive: Row) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        skill_type = row_field(passive, "SkillType")
        if skill_type == constants.PASSIVE_SKILL_TYPES.ATLAS:
            fields["is_atlas_passive"] = True
        elif skill_type == constants.PASSIVE_SKILL_TYPES.GENESIS:
            fields["is_genesis_passive"] = True
        self._handle_icon(fields, passive)
        self._write_stats(passive, fields)
        if self._skill_trees:
            by_id = self._index_for(self.table_name, "PassiveSkillGraphId")
            add_tree_links(
                fields,
                normalize(_int_value(row_field(passive, "PassiveSkillGraphId"))),
                self._skill_trees,
                by_id,
            )
        return fields


class AlternatePassiveSkillParser(AlternatePassives, parser.BaseParser):
    _allow_unnamed: bool = True
    _stat_limit: int | None = 2

    @override
    def _translation_file(self, _key: str) -> str:
        return get_translation_file(_key)

    _COPY_KEYS: ClassVar[ColumnMap] = (
        *IDENTITY,
        Column("AlternateTreeVersionsKey", "alternate_tree", game_id, when=bool),
        Column("RandomMin", "random_stats_min", when=positive),
        Column("RandomMax", "random_stats_max", when=positive),
    )
