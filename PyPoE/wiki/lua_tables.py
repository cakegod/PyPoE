"""Client rows shared by the two games' Lua modules, before wiki-specific formatting."""

from collections.abc import Mapping

from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.wiki.columns import Column, ColumnMap, lua_column, merge_rows, project
from PyPoE.wiki.description_tags import strip_keywords
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import WikiParser

OT_NAMES = ("Character", "Monster")


def ot_stats(builder, name: str, translations) -> list[dict[str, object]]:
    """Only nonzero object-template stats have a translation in the module."""
    stats = []
    for stat, value in builder.data_context.ot[f"Metadata/{name}s/{name}.ot"]["Stats"].items():
        if value == 0:
            continue
        translation = translations["stat_descriptions.csd"].get_translation(
            tags=[stat], values=[value]
        )
        stats.append(
            {
                "name": name,
                "id": stat,
                "value": value,
                "stat_text": strip_keywords(builder._format_tr(translation)) or "",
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


def unique_key(key: str, lookup: Mapping, label: str) -> str:
    if not key.strip() or key in lookup:
        msg = f"Empty or duplicate {label}: {key!r}"
        raise ValueError(msg)
    return key


def indexed_rows(table, columns: ColumnMap, *, source_ids=False):
    """Export a table and its one-based Lua lookup in the same pass."""
    rows = []
    lookup = {}
    for row in table:
        rows.append(project(row, columns, required=not source_ids))
        lookup[unique_key(game_id(row), lookup, "lookup ID")] = (
            row.rowid + 1 if source_ids else len(rows)
        )
    return rows, lookup


def monster(row):
    return {"monster_id": game_id(row), "name": row["Name"]}


class LuaTables(WikiParser):
    source_ids = False

    def minimap(self, parsed_args):
        column = Column if self.source_ids else lua_column
        icons, lookup = indexed_rows(
            self.rr["MinimapIcons.dat64"], (column("Id", "id"),), source_ids=self.source_ids
        )
        return self.schema.lua.modules(
            {"minimap_icons": icons, "minimap_icons_lookup": lookup}, "Minimap"
        )

    lowercase = False

    def ot(self, parsed_args):
        translations = self.data_context.translation_cache(merge_with_custom_file=True)
        tables = {
            f"{name.lower() if self.lowercase else name}_stats": ot_stats(self, name, translations)
            for name in OT_NAMES
        }
        return self.schema.lua.modules(tables, "Data tables")

    _TYPES: ColumnMap
    _RESISTANCES: ColumnMap
    _LIFE_SCALING = None
    life = "Life"
    required = False

    def monster(self, parsed_args):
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
        if self._LIFE_SCALING:
            tables["monster_life_scaling"] = merge_rows(
                self.rr, self._LIFE_SCALING, level="Level", required=True
            )
        return self.schema.lua.modules(tables, "Monster")

    _DATA: ColumnMap

    def _members(self, pack, entries, data, result):
        raise NotImplementedError

    def _extra_packs(self, result):
        pass

    def packs(self, parsed_args):
        result = ExporterResult()
        packs = {}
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
