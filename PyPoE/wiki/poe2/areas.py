from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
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
    ADD_INCLUDE = False
    INDENT = 33


class AreaCommandHandler(ExporterHandler):
    def __init__(self, sub_parser, *args, **kwargs):
        super().__init__(self, sub_parser, *args, **kwargs)
        self.parser = sub_parser.add_parser(
            "area",
            help="Area exporter",
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())

        area_sub = self.parser.add_subparsers()
        self.add_default_subparser_filters(
            sub_parser=area_sub,
            cls=AreaParser,
        )

        # Filtering
        area_filter_parser = area_sub.add_parser("filter", help="Extract areas using filters")
        self.add_default_parsers(
            parser=area_filter_parser,
            cls=AreaParser,
            func=AreaParser.by_filter,
        )
        area_filter_parser.add_argument(
            "-ft-id",
            "--filter-id",
            "--filter-metadata-id",
            help="Filter area IDs using a regular expression",
            type=str,
            dest="re_id",
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])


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
    _SKIP_AREAS_BY_ID = [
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
    ]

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
            lambda v: (
                v[0].replace("Art/Textures/Interface/LoadingImages/", "").replace(".dds", "")
                if v
                else ""
            ),
            when=bool,
        ),
        Column(
            "Connections",
            "connection_ids",
            lambda v: ", ".join(
                dict.fromkeys(
                    [
                        game_id(area)
                        for area in v
                        if game_id(area) not in AreaParser._SKIP_AREAS_BY_ID
                    ]
                ).keys()
            ),
            when=bool,
        ),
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
        r = ExporterResult()

        console("Removing disabled areas...")
        areas = [a for a in areas if game_id(a) not in self._SKIP_AREAS_BY_ID]
        areas = [
            a
            for a in areas
            if a["Name"]
            and not a["Name"].startswith("[DNT")
            and not a["Name"].startswith("[UNUSED")
        ]
        console("%s areas left for processing." % len(areas))

        if not areas:
            console(
                "No areas found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        console("Accessing additional data...")
        self.rr[self._MAPPINS_FILE_NAME].build_index("WorldAreasKeys")
        self.rr[self._ENDGAMEMAPS_FILE_NAME].build_index("WorldArea")
        console("Found %s areas, processing..." % len(areas))

        for area in areas:
            infobox = {}

            # Copy over simple fields from the .dat64
            infobox.update(project(area, self._COPY_KEYS))

            # for i, (tag, value) in enumerate(
            #    zip(area["SpawnWeight_TagsKeys"], area["SpawnWeight_Values"]), start=1
            # ):
            #    infobox["spawn_weight%s_tag" % i] = tag["Id"]
            #    infobox["spawn_weight%s_value" % i] = value

            # Flavour text
            flavour_text = None
            map_pins = self.rr[self._MAPPINS_FILE_NAME].index["WorldAreasKeys"].get(area)
            if map_pins:
                flavour_text = map_pins[0]["FlavourText"]
            endgame_map = self.rr[self._ENDGAMEMAPS_FILE_NAME].index["WorldArea"].get(area)
            if endgame_map:
                flavour_text = endgame_map["FlavourText"]
                # TODO: 0.5.0 changed biomes data, fix?
                # get_endgame_map_biomes(infobox, endgame_map)
            if flavour_text:
                infobox["flavour_text"] = flavour_text.replace("\n", "<br>").replace("\r", "")

            cond = WikiCondition(
                data=infobox,
                cmdargs=parsed_args,
            )

            r.add_result(
                text=cond,
                out_file="area_%s.txt" % infobox["id"],
                wiki_page=[
                    {
                        "page": "Area:" + self._format_wiki_title(game_id(area)),
                        "condition": cond,
                    },
                ],
                wiki_message="Area updater",
            )

        return r


def get_endgame_map_biomes(infobox, endgame_map):
    seen = set()
    biomes = []
    adjacent_biomes = []

    for ml in endgame_map["MapLocations"]:
        # Skip duplicate map locations
        if game_id(ml) in seen:
            continue
        seen.add(game_id(ml))

        biomes.extend(b["Name"] for b in ml["Biomes"])
        adjacent_biomes.extend(b["Name"] for b in ml["AdjacentBiomes"])

    # Remove duplicate biomes
    if biomes:
        infobox["biomes"] = ", ".join(dict.fromkeys(biomes))
    if adjacent_biomes:
        infobox["adjacent_biomes"] = ", ".join(dict.fromkeys(adjacent_biomes))
