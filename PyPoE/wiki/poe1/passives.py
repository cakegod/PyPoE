from PyPoE.game.constants import poe1 as constants
from PyPoE.wiki.columns import Column, ColumnMap, name_of, positive, project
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
from PyPoE.wiki.selection import add_tree_links
from PyPoE.wiki.selection import normalize as normalize


class PassiveSkillParser(PassiveBuilder, parser.BaseParser):
    _exclude_prefixes = ("royale",)
    _proxy_column = "IsProxyPassive"
    _stat_limit = 5
    _COPY_KEYS: ColumnMap = (
        *IDENTITY,
        REMINDERS,
        buff_ids(parser.BaseParser.schema),
        Column("SkillPointsGranted", "skill_points", when=positive),
        Column("AscendancyKey", "ascendancy_class", name_of, when=bool),
        Column("IsKeystone", "is_keystone", when=bool),
        Column("IsNotable", "is_notable", when=bool),
        Column("IsMultipleChoiceOption", "is_multiple_choice_option", when=bool),
        Column("IsMultipleChoice", "is_multiple_choice", when=bool),
        Column("IsJustIcon", "is_icon_only", when=bool),
        Column("IsJewelSocket", "is_jewel_socket", when=bool),
        Column("IsAscendancyStartingNode", "is_ascendancy_starting_node", when=bool),
        Column("IsAnointmentOnly", "is_anointment_only", when=bool),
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

    def _write_stats(self, passive, fields):
        for prefix, suffix in (("", ""), ("ruthless_", "Hardmode")):
            stats, values = self._stat_slots(passive, fields, prefix, suffix)
            text = self._stat_text(stats, values, get_translation_file(game_id(passive)))
            if text := self._buffs(passive, fields, len(stats) + 1, prefix, text):
                fields[prefix + "stat_text"] = text

    def _infobox(self, passive):
        fields = project(passive, self._COPY_KEYS)
        skill_type = passive["SkillType"]
        if skill_type == constants.PASSIVE_SKILL_TYPES.ATLAS:
            fields["is_atlas_passive"] = True
        elif skill_type == constants.PASSIVE_SKILL_TYPES.GENESIS:
            fields["is_genesis_passive"] = True
        self._handle_icon(fields, passive)
        self._write_stats(passive, fields)
        if self._skill_trees:
            by_id = self._index_for(self.table_name, "PassiveSkillGraphId")
            add_tree_links(
                fields, normalize(passive["PassiveSkillGraphId"]), self._skill_trees, by_id
            )
        return fields


class AlternatePassiveSkillParser(AlternatePassives, parser.BaseParser):
    _allow_unnamed = True
    _stat_limit = 2

    def _translation_file(self, key):
        return get_translation_file(key)

    _COPY_KEYS: ColumnMap = (
        *IDENTITY,
        Column("AlternateTreeVersionsKey", "alternate_tree", game_id, when=bool),
        Column("RandomMin", "random_stats_min", when=positive),
        Column("RandomMax", "random_stats_max", when=positive),
    )
