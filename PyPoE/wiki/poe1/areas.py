from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, name_of, positive, project, text_of
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import AreaSelection

__all__ = []


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "main_page",
        "release_version",
        "screenshot_ext",
        "vaal_area_spawn_chance",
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
    _ATLASNODE_FILE_NAME = "AtlasNode.datc64"
    _files = [
        _WORLDAREAS_FILE_NAME,
        _MAPPINS_FILE_NAME,
        _ATLASNODE_FILE_NAME,
    ]

    # Unreleased or disabled areas to avoid exporting to the wiki
    _SKIP_AREAS_BY_ID = [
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

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Name", "name", when=bool),
        Column("Act", "act"),
        Column("AreaLevel", "area_level", when=positive),
        Column("MaxLevel", "level_restriction_max", when=lambda v: v < 100),
        Column("AreaTypeTags", "area_type_tags", joined_ids, when=bool),
        Column("TagsKeys", "tags", joined_ids, when=bool),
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
            "Connections_WorldAreasKeys",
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
        Column("ParentTown_WorldAreasKey", "parent_area_id", game_id, when=bool),
        Column("ModsKeys", "modifier_ids", joined_ids, when=bool),
        Column("Bosses_MonsterVarietiesKeys", "boss_monster_ids", joined_ids, when=bool),
        Column("Monsters_MonsterVarietiesKeys", "monster_ids", joined_ids, when=bool),
        Column("FirstEntry_NPCTextAudioKey", "entry_text", text_of, when=bool),
        Column("FirstEntry_NPCsKey", "entry_npc", name_of, when=bool),
        Column("VaalArea", "vaal_area_ids", joined_ids, when=bool),
        Column("IsMapArea", "is_map_area", when=bool),
        Column("IsUniqueMapArea", "is_unique_map_area", when=bool),
        Column("IsTown", "is_town_area", when=bool),
        Column("IsHideout", "is_hideout_area", when=bool),
        Column("IsVaalArea", "is_vaal_area", when=bool),
        Column("IsLabyrinthArea", "is_labyrinth_area", when=bool),
        Column("IsLabyrinthAirlock", "is_labyrinth_airlock_area", when=bool),
        Column("IsLabyrinthBossArea", "is_labyrinth_boss_area", when=bool),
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
        self.rr[self._ATLASNODE_FILE_NAME].build_index("Area2")
        self.rr["MapSeries.dat64"].build_index("Id")
        console("Found %s areas, processing..." % len(areas))

        for area in areas:
            infobox = {}

            # Copy over simple fields from the .dat64
            infobox.update(project(area, self._COPY_KEYS))

            for i, (tag, value) in enumerate(
                zip(area["SpawnWeight_TagsKeys"], area["SpawnWeight_Values"], strict=False), start=1
            ):
                infobox["spawn_weight%s_tag" % i] = game_id(tag)
                infobox["spawn_weight%s_value" % i] = value

            # Flavour text
            flavour_text = None
            map_pins = self.rr[self._MAPPINS_FILE_NAME].index["WorldAreasKeys"].get(area)
            if map_pins:
                flavour_text = map_pins[0]["FlavourText"]
            atlas_nodes = self.rr[self._ATLASNODE_FILE_NAME].index["Area2"].get(area)
            if atlas_nodes:
                flavour_text = atlas_nodes[0]["FlavourText"]["Text"]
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
