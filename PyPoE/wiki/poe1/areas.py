"""PoE 1 areas with map pins, Atlas flavour text and spawn weights."""

from PyPoE.export.render import ExporterResult
from PyPoE.wiki.columns import (
    AREA_FLAGS,
    AREA_LEVEL,
    LOADING_SCREEN,
    Column,
    ColumnMap,
    add_weights,
    joined_ids,
    name_of,
    project,
    text_of,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.selection import AreaSelection

__all__ = []


class AreaParser(AreaSelection[ExporterResult], parser.BaseParser):
    _SKIP_AREAS_BY_ID = frozenset(
        """NULL AncestralTrialTest AnyAfflictionEndgameArea
        AnyCorruptedSideArea AnyUberTabTrial BetrayalTest BlackTest CharacterSelect Delve_Empty
        Design DGRMulti GuildHideout__ HideoutTencentApocalypse HideoutYaochi InvasionBoss
        Kitavafilming PersonalHideout PetFlats Programming Programming_Lite TGRMulti VFXTest""".split()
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
        Column("IsVaalArea", "is_vaal_area", when=bool),
        Column("IsLabyrinthArea", "is_labyrinth_area", when=bool),
        Column("IsLabyrinthAirlock", "is_labyrinth_airlock_area", when=bool),
        Column("IsLabyrinthBossArea", "is_labyrinth_boss_area", when=bool),
        Column("HasWaypoint", "has_waypoint", when=bool),
    )

    def export(self, parsed_args, areas):
        pages = ExporterResult()
        pins = self._index_for("MapPins.datc64", "WorldAreasKeys")
        nodes = self._index_for("AtlasNode.datc64", "Area2")
        for area in areas:
            key, name = game_id(area), area["Name"]
            if key in self._SKIP_AREAS_BY_ID or not name or name.startswith(("[DNT", "[UNUSED")):
                continue
            infobox = project(area, self._COPY_KEYS)
            add_weights(infobox, "spawn", area["SpawnWeight_TagsKeys"], area["SpawnWeight_Values"])
            flavour = None
            if atlas := nodes.get(area):
                flavour = atlas[0]["FlavourText"]["Text"]
            elif pin := pins.get(area):
                flavour = pin[0]["FlavourText"]
            if flavour:
                infobox["flavour_text"] = self._format_lines([flavour])
            pages.add_template(
                1,
                "area",
                infobox,
                parsed_args,
                title="Area:" + self._format_wiki_title(key),
                out_file=f"area_{key}.txt",
            )

        return pages
