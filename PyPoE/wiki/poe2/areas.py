from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterResult, TemplateHandler
from PyPoE.wiki.selection import AreaSelection

__all__ = []


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "is_underground",
        "entry_text",  # temp
        "screenshot",
        "screenshot_ext",
        "main_page",
        "release_version",
        "removal_version",
    )

    NAME = "Area"


class AreaCommandHandler(TemplateHandler):
    def __init__(self, sub_parser, *args, **kwargs):
        commands = self.commands(sub_parser, "area", "Area exporter")
        self.add_filtered_commands(commands, AreaParser)


def _connection_ids(areas):
    ids = dict.fromkeys(map(game_id, areas))
    return ", ".join(key for key in ids if key not in AreaParser._SKIP_AREAS_BY_ID)


class AreaParser(AreaSelection[ExporterResult], parser.BaseParser):
    _WORLDAREAS_FILE_NAME = "WorldAreas.datc64"
    _MAPPINS_FILE_NAME = "MapPins.datc64"
    _ENDGAMEMAPS_FILE_NAME = "EndgameMaps.datc64"
    _files = [
        _WORLDAREAS_FILE_NAME,
        _MAPPINS_FILE_NAME,
        _ENDGAMEMAPS_FILE_NAME,
    ]

    # Unreleased or disabled areas to avoid exporting to the wiki
    _SKIP_AREAS_BY_ID = {
        "NULL",  # 0.1.0
        "TN_WorldMap",
        "CharacterSelect",
        "G_login",
        "BlackTest",  # 0.3.1
        "Design",  # 0.3.1
        "Design_Lite",  # 0.3.1
        "Programming",  # 0.3.1
        "Programming_Lite",  # 0.3.1
        "G1_WorldMap",
        "G2_WorldMap",
        "G3_WorldMap",
        "G4_WorldMap",
        "G5_WorldMap",
        "G6_WorldMap",
        "G1_10",
        "G2_3s",
        "G2_8a",
        "G2_11",
        "G3_15",
        "G4_6",  # 0.3.0
        "G4_9_",  # 0.3.0
        "G4_12",  # 0.3.0
        "G4_14",  # 0.3.0
        "CurrentTown",  # 0.4.0
    }

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Name", "name", when=bool),
        Column("Act", "act"),
        Column("AreaLevel", "area_level", when=positive),
        Column("MaxLevel", "level_restriction_max", when=lambda v: v < 100),
        Column("Tags", "tags", joined_ids, when=bool),
        Column(
            "LoadingScreens",
            "loading_screen",
            lambda v: v[0].replace("Art/Textures/Interface/LoadingImages/", "").replace(".dds", ""),
            when=bool,
        ),
        Column("Connections", "connection_ids", _connection_ids, when=bool),
        Column("ParentTown", "parent_area_id", game_id, when=bool),
        Column("AreaMods", "modifier_ids", joined_ids, when=bool),
        Column("Bosses", "boss_monster_ids", joined_ids, when=bool),
        # Booleans
        Column("IsMapArea", "is_map_area", when=bool),
        Column("IsUniqueMapArea", "is_unique_map_area", when=bool),
        Column("IsTown", "is_town_area", when=bool),
        Column("IsHideout", "is_hideout_area", when=bool),
        Column("HasWaypoint", "has_waypoint", when=bool),
    )

    def export(self, parsed_args, areas):
        pages = ExporterResult()

        areas = [
            area
            for area in areas
            if game_id(area) not in self._SKIP_AREAS_BY_ID and parser.visible_name(area["Name"])
        ]
        if not areas:
            console(
                "No areas found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return pages

        pins = self._index_for(self._MAPPINS_FILE_NAME, "WorldAreasKeys")
        maps = self._index_for(self._ENDGAMEMAPS_FILE_NAME, "WorldArea")
        console(f"Found {len(areas)} areas, processing...")
        for area in areas:
            infobox = project(area, self._COPY_KEYS)
            source = maps.get(area)
            if not source and (locations := pins.get(area)):
                source = locations[0]
            if source and source["FlavourText"]:
                infobox["flavour_text"] = self._format_lines([source["FlavourText"]])

            pages.add_template(
                WikiCondition(infobox, parsed_args),
                title="Area:" + self._format_wiki_title(game_id(area)),
                out_file=f"area_{infobox['id']}.txt",
                message="Area updater",
            )

        return pages


def get_endgame_map_biomes(infobox, endgame_map):
    locations = {}
    for location in endgame_map["MapLocations"]:
        key = game_id(location)
        if key not in locations:
            locations[key] = location
    for column, key in (("Biomes", "biomes"), ("AdjacentBiomes", "adjacent_biomes")):
        names = dict.fromkeys(biome["Name"] for row in locations.values() for biome in row[column])
        if names:
            infobox[key] = ", ".join(names)
