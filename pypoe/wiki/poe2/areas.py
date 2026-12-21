"""Build area pages from world records and their area-level map pins."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from functools import cached_property
from typing import ClassVar, TypeGuard, override

from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.wiki.areas import AreaBuilder
from pypoe.wiki.columns import (
    AREA_FLAGS,
    AREA_LEVEL,
    LOADING_SCREEN,
    Column,
    ColumnMap,
    joined_ids,
)
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2 import parser
from pypoe.wiki.selection import Row
lazy from pypoe.export.render import ExporterResult
lazy from pypoe.wiki.model import Record

# Internal scenes and world-map screens are not playable areas.
_SCENES = frozenset(
    [
        "NULL",
        "TN_WorldMap",
        "CharacterSelect",
        "G_login",
        "GallowsLoginFilming",
        "BlackTest",
        "Design",
        "Design_Lite",
        "Programming",
        "Programming_Lite",
        "CurrentTown",
        "G1_WorldMap",
        "G2_WorldMap",
        "G3_WorldMap",
        "G4_WorldMap",
        "G5_WorldMap",
        "G6_WorldMap",
    ]
)
# Retain known exclusions until a playable version can be verified.
_UNRELEASED = frozenset(
    ["G1_10", "G2_3s", "G2_8a", "G2_11", "G3_15", "G4_6", "G4_9_", "G4_12", "G4_14"]
)


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


RowLike = Row | Mapping[str, object]


def _get(row: RowLike, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    if isinstance(row, IndexResult) and len(row) == 1:
        return row.only().get(key)
    return None


def _records(row: RowLike, key: str) -> list[object]:
    value = _get(row, key)
    if isinstance(value, (DatRecord, IndexResult)) or _is_mapping(value):
        return [value]
    if _is_list(value):
        result: list[object] = []
        result.extend(value)
        return result
    return []


def _text(row: RowLike, key: str) -> str:
    value = _get(row, key)
    return value if isinstance(value, str) else ""


def _playable(area: RowLike) -> bool:
    key = game_id(area)
    return (
        key not in _SCENES
        and key not in _UNRELEASED
        and parser.visible_name(_text(area, "Name"))
        and not any(game_id(flag) == "NEVER_SET" for flag in _records(area, "RequiredFlags"))
    )


def _distinct(rows: Iterable[object]) -> str:
    return ", ".join(dict.fromkeys(map(game_id, rows)))


class AreaParser(AreaBuilder, parser.BaseParser):
    _COPY_KEYS: ClassVar[ColumnMap] = (
        *AREA_LEVEL,
        Column("Tags", "tags", joined_ids, when=bool),
        LOADING_SCREEN,
        Column("ParentTown", "parent_area_id", game_id, when=bool),
        Column("AreaMods", "modifier_ids", joined_ids, when=bool),
        Column("Bosses", "boss_monster_ids", _distinct, when=bool),
        # Booleans
        *AREA_FLAGS,
        Column("HasWaypoint", "has_waypoint", when=bool),
    )

    @cached_property
    def _flavour(self) -> dict[str, set[str]]:
        texts: defaultdict[str, set[str]] = defaultdict(set)
        # The singular WorldArea on a pin also identifies quests and bosses.
        # Only WorldAreasKeys describes the area itself.
        for pin in self.rr["MapPins.datc64"]:
            flavour = _text(pin, "FlavourText")
            for area in _records(pin, "WorldAreasKeys"):
                if bool(flavour):
                    texts[game_id(area)].add(flavour)
        for row in self.rr["EndgameMaps.datc64"]:
            world_area = _get(row, "WorldArea")
            flavour = _text(row, "FlavourText")
            if bool(bool(world_area) and flavour):
                texts[game_id(world_area)].add(flavour)
        return texts

    @override
    def _available(self, area: Row, key: str, pages: ExporterResult) -> bool:
        name = _text(area, "Name")
        if key in _SCENES:
            return False
        if not bool(key) or not bool(name):
            pages.skipped.append((key or name or "?", "Missing area ID or name"))
            return False
        if _playable(area):
            return True
        if parser.visible_name(name):
            pages.skipped.append((key, "Unverified or disabled area"))
        return False

    @override
    def _annotate(self, area: Row, record: Record) -> None:
        visible: list[object] = []
        excluded: list[object] = []
        for row in _records(area, "Connections"):
            if isinstance(row, (DatRecord, IndexResult)) or _is_mapping(row):
                (visible if _playable(row) else excluded).append(row)
        links = _distinct(visible)
        if bool(links):
            record.fields["connection_ids"] = links
        if bool(excluded):
            record.issues.append("Omitted connections to excluded areas: " + _distinct(excluded))
        texts = self._flavour.get(record.key)
        if bool(texts):
            if len(texts) > 1:
                record.issues.append("Conflicting area flavour text in map pins or endgame maps")
            elif not parser.visible_name(text := next(iter(texts))):
                record.issues.append("The client marks the area flavour text as unfinished")
            else:
                record.fields["flavour_text"] = self._format_lines([text])
