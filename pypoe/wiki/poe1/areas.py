"""PoE 1 areas with map pins, Atlas flavour text and spawn weights."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from typing_extensions import override

from pypoe.wiki.areas import AreaBuilder
from pypoe.wiki.columns import (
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
from pypoe.wiki.game_id import GameIdSource, game_id
from pypoe.wiki.poe1 import parser
from pypoe.wiki.poe1.parser import (
    as_row,
    index_rows,
    row_field,
    row_text,
    row_values,
    value_rows,
)

if TYPE_CHECKING:
    from pypoe.export.render import ExporterResult
    from pypoe.wiki.model import Record
    from pypoe.wiki.selection import Row

__all__ = []


_SKIP_AREAS_BY_ID: frozenset[str] = frozenset(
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


def _connection_ids(rows: object) -> object:
    keys = (game_id(row) for row in value_rows(rows) if game_id(row) not in _SKIP_AREAS_BY_ID)
    return ", ".join(dict.fromkeys(keys))


class AreaParser(AreaBuilder, parser.BaseParser):
    _SKIP_AREAS_BY_ID: ClassVar[frozenset[str]] = _SKIP_AREAS_BY_ID

    _COPY_KEYS: ClassVar[ColumnMap] = (
        *AREA_LEVEL,
        Column("AreaTypeTags", "area_type_tags", joined_ids, when=bool),
        Column("TagsKeys", "tags", joined_ids, when=bool),
        LOADING_SCREEN,
        Column(
            "Connections_WorldAreasKeys",
            "connection_ids",
            _connection_ids,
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

    @override
    def _available(self, area: Row, key: str, pages: ExporterResult) -> bool:
        del pages
        name = row_text(area, "Name")
        return bool(
            key not in self._SKIP_AREAS_BY_ID and name and not name.startswith(("[DNT", "[UNUSED"))
        )

    @override
    def _annotate(self, area: Row, record: Record) -> None:
        tags: list[GameIdSource] = list(value_rows(row_field(area, self.schema.spawn_tags)))
        weights = [
            value for value in row_values(area, "SpawnWeight_Values") if isinstance(value, int)
        ]
        add_weights(record.fields, "spawn", tags, weights)
        atlas = index_rows(self._index_for("AtlasNode.datc64", "Area2"), area)
        flavour: object = None
        if atlas:
            text = as_row(row_field(atlas[0], "FlavourText"))
            flavour = row_field(text, "Text") if text is not None else None
        else:
            pins = index_rows(self._index_for("MapPins.datc64", "WorldAreasKeys"), area)
            if pins:
                flavour = row_field(pins[0], "FlavourText")
            else:
                return
        if flavour:
            record.fields["flavour_text"] = self._format_lines([str(flavour)])
