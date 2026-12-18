"""PoE 1 areas with map pins, Atlas flavour text and spawn weights."""

from PyPoE.wiki.areas import AreaBuilder
from PyPoE.wiki.columns import (
    AREA_FLAGS,
    AREA_LEVEL,
    LOADING_SCREEN,
    Column,
    ColumnMap,
    add_weights,
    copied,
    joined_ids,
    name_of,
    text_of,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser

__all__ = []


class AreaParser(AreaBuilder, parser.BaseParser):
    _SKIP_AREAS_BY_ID = frozenset(
        [
            "NULL",
            "AncestralTrialTest",
            "AnyAfflictionEndgameArea",
            "AnyCorruptedSideArea",
            "AnyUberTabTrial",
            "BetrayalTest",
            "BlackTest",
            "CharacterSelect",
            "Delve_Empty",
            "Design",
            "DGRMulti",
            "GuildHideout__",
            "HideoutTencentApocalypse",
            "HideoutYaochi",
            "InvasionBoss",
            "Kitavafilming",
            "PersonalHideout",
            "PetFlats",
            "Programming",
            "Programming_Lite",
            "TGRMulti",
            "VFXTest",
        ]
    )

    _COPY_KEYS: ColumnMap = (
        *AREA_LEVEL,
        Column("AreaTypeTags", "area_type_tags", joined_ids, when=bool),
        Column("TagsKeys", "tags", joined_ids, when=bool),
        LOADING_SCREEN,
        Column(
            "Connections_WorldAreasKeys",
            "connection_ids",
            lambda rows: ", ".join(
                dict.fromkeys(
                    key for key in map(game_id, rows) if key not in AreaParser._SKIP_AREAS_BY_ID
                )
            ),
            when=bool,
        ),
        Column("ParentTown_WorldAreasKey", "parent_area_id", game_id, when=bool),
        Column("ModsKeys", "modifier_ids", joined_ids, when=bool),
        Column("Bosses_MonsterVarietiesKeys", "boss_monster_ids", joined_ids, when=bool),
        Column("Monsters_MonsterVarietiesKeys", "monster_ids", joined_ids, when=bool),
        Column("FirstEntry_NPCTextAudioKey", "entry_text", text_of, when=bool),
        Column("FirstEntry_NPCsKey", "entry_npc", name_of, when=bool),
        Column("VaalArea", "vaal_area_ids", joined_ids, when=bool),
        *AREA_FLAGS,
        *copied("IsVaalArea", "IsLabyrinthArea", when=bool),
        Column("IsLabyrinthAirlock", "is_labyrinth_airlock_area", when=bool),
        *copied("IsLabyrinthBossArea", "HasWaypoint", when=bool),
    )

    def _available(self, area, key, pages):
        name = area["Name"]
        return (
            key not in self._SKIP_AREAS_BY_ID and name and not name.startswith(("[DNT", "[UNUSED"))
        )

    def _annotate(self, area, record):
        add_weights(
            record.fields, "spawn", area[self.schema.spawn_tags], area["SpawnWeight_Values"]
        )
        if atlas := self._index_for("AtlasNode.datc64", "Area2").get(area):
            text = atlas[0]["FlavourText"]
            flavour = text["Text"] if text else None
        elif pin := self._index_for("MapPins.datc64", "WorldAreasKeys").get(area):
            flavour = pin[0]["FlavourText"]
        else:
            return
        if flavour:
            record.fields["flavour_text"] = self._format_lines([flavour])
