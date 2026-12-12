"""
Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/poe2wiki/parsers/area.py                      |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================



Agreement
===============================================================================

See PyPoE/LICENSE

Documentation
===============================================================================

Public API
-------------------------------------------------------------------------------

Interal API
-------------------------------------------------------------------------------
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import re
from functools import partialmethod

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.poe2wiki import parser
from PyPoE.cli.exporter.poe2wiki.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.catalog import AREA
from PyPoE.cli.exporter.wiki_common.columns import (
    Column,
    id_of,
    joined_ids,
    positive,
    project,
)

# self
from PyPoE.cli.exporter.wiki_common.model import Export
from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate

# 3rd-party


# =============================================================================
# Globals
# =============================================================================

__all__ = []

# =============================================================================
# Classes
# =============================================================================


class AreaTemplate(WikiTemplate):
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
    def __init__(self, sub_parser):
        AREA.register(self, sub_parser, AreaParser)


class AreaParser(parser.BaseParser):
    _WORLDAREAS_FILE_NAME = "WorldAreas.datc64"
    _MAPPINS_FILE_NAME = "MapPins.datc64"
    _ENDGAMEMAPS_FILE_NAME = "EndgameMaps.datc64"
    _files = [
        _WORLDAREAS_FILE_NAME,
        _MAPPINS_FILE_NAME,
        _ENDGAMEMAPS_FILE_NAME,
    ]

    _area_column_index_filter = partialmethod(
        parser.BaseParser._column_index_filter,
        dat_file_name=_WORLDAREAS_FILE_NAME,
        error_msg="Several areas have not been found:\n%s",
    )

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

    _COPY_KEYS = (
        Column("Id", "id"),
        Column("Name", "name", when=bool),
        Column("Act", "act"),
        Column("AreaLevel", "area_level", when=positive),
        Column("MaxLevel", "level_restriction_max", when=lambda v: v < 100),
        # (
        #    "AreaType_TagsKeys",
        #    {
        #        "template": "area_type_tags",
        #        "condition": lambda v: v,
        #        "format": lambda v: ", ".join([tag["Id"] for tag in v]),
        #    },
        # ),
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
                    [area["Id"] for area in v if area["Id"] not in AreaParser._SKIP_AREAS_BY_ID]
                ).keys()
            ),
            when=bool,
        ),
        Column("ParentTown", "parent_area_id", id_of, when=bool),
        Column("AreaMods", "modifier_ids", joined_ids, when=bool),
        Column("Bosses", "boss_monster_ids", joined_ids, when=bool),
        # (
        #    "Monsters_MonsterVarietiesKeys",
        #    {
        #        "template": "monster_ids",
        #        "condition": lambda v: v,
        #        "format": lambda v: ", ".join([mv["Id"] for mv in v]),
        #    },
        # ),
        # (
        #    "VaalArea",
        #    {
        #        "template": "vaal_area_ids",
        #        "condition": lambda v: v,
        #        "format": lambda v: ", ".join([a["Id"] for a in v]),
        #    },
        # ),
        # Booleans
        Column("IsMapArea", "is_map_area", when=bool),
        Column("IsUniqueMapArea", "is_unique_map_area", when=bool),
        Column("IsTown", "is_town_area", when=bool),
        Column("IsHideout", "is_hideout_area", when=bool),
        Column("HasWaypoint", "has_waypoint", when=bool),
    )

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr[self._WORLDAREAS_FILE_NAME][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Id", arg_list=parsed_args.id),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._area_column_index_filter(column_id="Name", arg_list=parsed_args.name),
        )

    def by_filter(self, parsed_args):
        re_id = re.compile(parsed_args.re_id) if parsed_args.re_id else None

        areas = []
        for row in self.rr[self._WORLDAREAS_FILE_NAME]:
            if re_id:
                if not re_id.match(row["Id"]):
                    continue
            areas.append(row)

        return self.export(parsed_args, areas)

    def export(self, parsed_args, areas):
        r: list[Export] = []

        console("Removing disabled areas...")
        areas = [a for a in areas if a["Id"] not in self._SKIP_AREAS_BY_ID]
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

            r.append(
                Export(
                    page="Area:" + self._format_wiki_title(infobox["id"]),
                    filename="area_%s.txt" % infobox["id"],
                    content=AreaTemplate(infobox, parsed_args.format),
                    summary="Area updater",
                )
            )

        return r


# =============================================================================
# Functions
# =============================================================================


def get_endgame_map_biomes(infobox, endgame_map):
    seen = set()
    biomes = []
    adjacent_biomes = []

    for ml in endgame_map["MapLocations"]:
        # Skip duplicate map locations
        if ml["Id"] in seen:
            continue
        seen.add(ml["Id"])

        biomes.extend(b["Name"] for b in ml["Biomes"])
        adjacent_biomes.extend(b["Name"] for b in ml["AdjacentBiomes"])

    # Remove duplicate biomes
    if biomes:
        infobox["biomes"] = ", ".join(dict.fromkeys(biomes))
    if adjacent_biomes:
        infobox["adjacent_biomes"] = ", ".join(dict.fromkeys(adjacent_biomes))
