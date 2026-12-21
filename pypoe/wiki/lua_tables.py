"""Client rows shared by the two games' Lua modules, before wiki-specific formatting."""

from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar

from pypoe.export.render import ExporterResult
from pypoe.wiki.columns import Column, ColumnMap, lua_column, merge_rows, project
from pypoe.wiki.description_tags import strip_keywords
from pypoe.wiki.game_id import game_id
from pypoe.wiki.model import POE2
from pypoe.wiki.parser_base import WikiParser
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.game.formats.translations import TranslationFileCache

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from pypoe.game.formats.dat import DatRecord, RelationalReader

OT_NAMES = ("Character", "Monster")


def ot_stats(
    builder: WikiParser, name: str, translations: TranslationFileCache
) -> list[dict[str, object]]:
    """Only nonzero object-template stats have a translation in the module.

    Returns:
        The computed value."""
    stats: list[dict[str, object]] = []
    section = builder.data_context.ot[f"Metadata/{name}s/{name}.ot"]["Stats"]
    for stat, value in section.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value == 0:
            continue
        translation = translations["stat_descriptions.csd"].get_translation(
            tags=[stat], values=[value]
        )
        stats.append(
            {
                "name": name,
                "id": stat,
                "value": value,
                "stat_text": strip_keywords(builder.format_translation(translation)) or "",
            }
        )
    return stats


_MAP_DIFFICULTY = {
    "MonsterMapDifficulty.dat64": (
        lua_column("LifePercentIncrease", "life"),
        lua_column("DamagePercentIncrease", "damage"),
    ),
    "MonsterMapBossDifficulty.dat64": (
        lua_column("BossLifePercentIncrease", "boss_life"),
        lua_column("BossDamagePercentIncrease", "boss_damage"),
        lua_column("BossIncItemQuantity", "boss_item_quantity"),
        lua_column("BossIncItemRarity", "boss_item_rarity"),
    ),
}


def project_table(
    reader: RelationalReader, table: str, columns: ColumnMap, *, required: bool = False
) -> list[dict[str, object]]:
    return [project(row, columns, required=required) for row in reader[table]]


def unique_key(key: str, lookup: Mapping[str, object], label: str) -> str:
    if not bool(key.strip()) or key in lookup:
        raise ValueError(f"Empty or duplicate {label}: {key!r}")
    return key


def indexed_rows(
    table: Iterable[DatRecord], columns: ColumnMap, *, source_ids: bool = False
) -> tuple[list[dict[str, object]], dict[str, int]]:
    """Export a table and its one-based Lua lookup in the same pass.

    Returns:
        The computed value."""
    rows: list[dict[str, object]] = []
    lookup: dict[str, int] = {}
    for row in table:
        rows.append(project(row, columns, required=not source_ids))
        lookup[unique_key(game_id(row), lookup, "lookup ID")] = (
            row.rowid + 1 if source_ids else len(rows)
        )
    return rows, lookup


def monster(row: DatRecord) -> dict[str, object]:
    return {"monster_id": game_id(row), "name": row["Name"]}


class LuaTables(WikiParser):
    source_ids: ClassVar[bool] = False
    lowercase: ClassVar[bool] = False
    _TYPES: ClassVar[ColumnMap]
    _RESISTANCES: ClassVar[ColumnMap]
    _LIFE_SCALING: ClassVar[Mapping[str, ColumnMap]] = MappingProxyType({})
    life: ClassVar[str] = "Life"
    required: ClassVar[bool] = False
    _DATA: ClassVar[ColumnMap]

    def minimap(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        column = Column if self.source_ids else lua_column
        icons, lookup = indexed_rows(
            self.rr["MinimapIcons.dat64"], (column("Id", "id"),), source_ids=self.source_ids
        )
        return self.schema.lua.modules(
            {"minimap_icons": icons, "minimap_icons_lookup": lookup}, "Minimap"
        )

    def ot(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        translations = self.data_context.translation_cache(merge_with_custom_file=True)
        tables = {
            f"{name.lower() if self.lowercase else name}_stats": ot_stats(self, name, translations)
            for name in OT_NAMES
        }
        return self.schema.lua.modules(tables, "Data tables")

    def monster(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        column = lua_column if self.required else Column
        base = (
            column("DisplayLevel", "level", int),
            column("Damage", "damage"),
            column("Evasion", "evasion"),
            column("Armour", "armour"),
            column("Accuracy", "accuracy"),
            column(self.life, "life"),
            column("Experience", "experience"),
            column("AllyLife", "summon_life"),
        )
        tables = {
            "monster_types": project_table(
                self.rr, "MonsterTypes.dat64", self._TYPES, required=self.required
            ),
            "monster_resistances": project_table(
                self.rr, "MonsterResistances.dat64", self._RESISTANCES, required=self.required
            ),
            "monster_base_stats": project_table(
                self.rr, "DefaultMonsterStats.dat64", base, required=self.required
            ),
            "monster_map_multipliers": merge_rows(
                self.rr, _MAP_DIFFICULTY, level="MapLevel", required=True
            ),
        }
        if bool(self._LIFE_SCALING):
            tables["monster_life_scaling"] = merge_rows(
                self.rr, self._LIFE_SCALING, level="Level", required=True
            )
        return self.schema.lua.modules(tables, "Monster")

    def _members(
        self,
        pack: object,
        entries: Iterable[object],
        data: dict[str, object],
        result: ExporterResult,
    ) -> None:
        del pack, entries, data, result
        raise NotImplementedError(f"{type(self).__name__} must implement _members")

    def _extra_packs(self, result: ExporterResult) -> None:
        if self.schema.game != POE2.game:
            raise NotImplementedError(f"Game {self.schema.game} must implement _extra_packs")
        del result

    def packs(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        result = ExporterResult()
        packs: dict[str, dict[str, object]] = {}
        entries = self._index_for("MonsterPackEntries.dat64", "MonsterPacksKey")
        for pack in self.rr["MonsterPacks.dat64"]:
            key = unique_key(game_id(pack), packs, "monster pack ID")
            data = project(pack, self._DATA, required=True)
            self._members(pack, entries.get(pack, ()), data, result)
            packs[key] = data
        result.append(
            self.schema.lua.module("monster_packs", "Monster_packs/data", packs, br=False)
        )
        self._extra_packs(result)
        return result
