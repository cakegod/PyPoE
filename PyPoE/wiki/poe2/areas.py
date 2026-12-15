"""Build area pages from world records and their area-level map pins."""

from collections import defaultdict
from functools import cached_property

from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, positive, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.selection import AreaSelection


class WikiCondition(parser.WikiCondition):
    NAME = "Area"


# Internal scenes and world-map screens are not playable areas.
_SCENES = frozenset(
    """NULL TN_WorldMap CharacterSelect G_login GallowsLoginFilming BlackTest Design
    Design_Lite Programming Programming_Lite CurrentTown G1_WorldMap G2_WorldMap
    G3_WorldMap G4_WorldMap G5_WorldMap G6_WorldMap""".split()
)
# Retain known exclusions until a playable version can be verified.
_UNRELEASED = frozenset("G1_10 G2_3s G2_8a G2_11 G3_15 G4_6 G4_9_ G4_12 G4_14".split())


def _available(area) -> bool:
    key = game_id(area)
    return (
        key not in _SCENES
        and key not in _UNRELEASED
        and parser.visible_name(area["Name"])
        and not any(game_id(flag) == "NEVER_SET" for flag in area["RequiredFlags"] or ())
    )


def _distinct(rows):
    return ", ".join(dict.fromkeys(map(game_id, rows)))


class AreaParser(AreaSelection[ExporterResult], parser.BaseParser):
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
        Column("ParentTown", "parent_area_id", game_id, when=bool),
        Column("AreaMods", "modifier_ids", joined_ids, when=bool),
        Column("Bosses", "boss_monster_ids", _distinct, when=bool),
        # Booleans
        Column("IsMapArea", "is_map_area", when=bool),
        Column("IsUniqueMapArea", "is_unique_map_area", when=bool),
        Column("IsTown", "is_town_area", when=bool),
        Column("IsHideout", "is_hideout_area", when=bool),
        Column("HasWaypoint", "has_waypoint", when=bool),
    )

    @cached_property
    def _flavour(self) -> dict[str, set[str]]:
        texts = defaultdict(set)
        # The singular WorldArea on a pin also identifies quests and bosses.
        # Only WorldAreasKeys describes the area itself.
        for pin in self.rr["MapPins.datc64"]:
            for area in pin["WorldAreasKeys"]:
                if pin["FlavourText"]:
                    texts[game_id(area)].add(pin["FlavourText"])
        for row in self.rr["EndgameMaps.datc64"]:
            if row["WorldArea"] and row["FlavourText"]:
                texts[game_id(row["WorldArea"])].add(row["FlavourText"])
        return texts

    def export(self, parsed_args, areas):
        pages = ExporterResult()
        for area in areas:
            key = game_id(area)
            if key in _SCENES:
                continue
            if not key or not area["Name"]:
                pages.skipped.append((key or area["Name"] or "?", "Missing area ID or name"))
                continue
            if not _available(area):
                if parser.visible_name(area["Name"]):
                    pages.skipped.append((key, "Unverified or disabled area"))
                continue

            infobox = project(area, self._COPY_KEYS)
            visible, excluded = [], []
            for row in area["Connections"]:
                (visible if _available(row) else excluded).append(row)
            links = _distinct(visible)
            if links:
                infobox["connection_ids"] = links
            issues = []
            if excluded:
                issues.append("Omitted connections to excluded areas: " + _distinct(excluded))
            texts = self._flavour.get(key)
            if texts:
                if len(texts) > 1:
                    issues.append("Conflicting area flavour text in map pins or endgame maps")
                elif not parser.visible_name(text := next(iter(texts))):
                    issues.append("The client marks the area flavour text as unfinished")
                else:
                    infobox["flavour_text"] = self._format_lines([text])

            pages.add_template(
                WikiCondition(infobox, parsed_args),
                title="Area:" + self._format_wiki_title(key),
                out_file=f"area_{key}.txt",
                hold=". ".join(issues),
            )
        return pages
