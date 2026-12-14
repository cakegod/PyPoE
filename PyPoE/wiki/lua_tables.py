"""Client rows shared by the two games' Lua modules, before wiki-specific formatting."""

from collections.abc import Callable

from PyPoE.game.formats.dat import RelationalReader
from PyPoE.wiki.columns import ColumnMap, lua_column, merge_rows, project

OT_NAMES = ("Character", "Monster")


def ot_stats(builder, name: str, strip_keywords: Callable[[str], str]) -> list[dict[str, object]]:
    """Only nonzero object-template stats have a translation in the module."""
    stats = []
    for stat, value in builder.ot[f"Metadata/{name}s/{name}.ot"]["Stats"].items():
        if value == 0:
            continue
        translation = builder.tc["stat_descriptions.csd"].get_translation(
            tags=[stat], values=[value], full_result=True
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


def monster_tables(
    reader: RelationalReader,
    *,
    types: ColumnMap,
    resistances: ColumnMap,
    base_stats: ColumnMap,
    required: bool,
) -> dict[str, list[dict[str, object]]]:
    """Keep client order for single tables. Only the map and boss rows need a level join."""

    return {
        "monster_types": project_table(reader, "MonsterTypes.dat64", types, required=required),
        "monster_resistances": project_table(
            reader, "MonsterResistances.dat64", resistances, required=required
        ),
        "monster_base_stats": project_table(
            reader, "DefaultMonsterStats.dat64", base_stats, required=required
        ),
        "monster_map_multipliers": merge_rows(
            reader, _MAP_DIFFICULTY, level="MapLevel", required=True
        ),
    }
