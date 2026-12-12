"""PoE 2 Lua data modules, in release order."""

from collections.abc import Mapping

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import ColumnMap, lua_column, merge_rows, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tokens import lua_format_value as lua_format_value
from PyPoE.wiki.lua_tokens import markup_to_wiki as markup_to_wiki
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.page import ExporterResult, PageCandidate, PageResult
from PyPoE.wiki.poe2.parser import BaseParser, strip_keywords
from PyPoE.wiki.poe2.publisher import ExporterHandler

__all__ = ["LuaHandler"]


class LuaFormatter:
    @classmethod
    def format_module(cls, data, indent=0, br=True):
        return f"local data = {cls.format_value(data, indent + 1, br)}\nreturn data"

    @classmethod
    def format_module_group(cls, data, parts, indent=0, br=True):
        lines = ["local data = {}"]
        for index, name in enumerate(parts):
            lines.append(f"data.{name} = {cls.format_value(data[index], indent + 1, br)}")
        return "\n".join([*lines, "return data"])

    @staticmethod
    def format_key(key):
        key = str(key)
        return key if key.isidentifier() else f"['{key}']"

    @classmethod
    def format_value(cls, value, indent=2, br=True, prev=None):
        """Keep list items indented and dictionary values on the same line as their key."""
        pad = "\t" * (indent - 1)
        prefix = pad if prev == "list" else ""
        if isinstance(value, bool):
            return prefix + str(value).lower()
        if isinstance(value, (int, float)):
            return prefix + str(value)
        if isinstance(value, str):
            text = (
                value.replace("'", "\\'").replace("\n", "<br>" if br else "\\n").replace("\r", "")
            )
            return f"{prefix}'{text}'"
        if isinstance(value, (tuple, set, list)):
            body = ",\n".join(cls.format_value(v, indent + 1, br, "list") for v in value)
            return f"{prefix}{{\n{body}\n{pad}}}"
        if isinstance(value, dict):
            if not value:
                return "{}"
            prefix = "" if prev == "dict" else pad
            body = "\n".join(
                f"{pad}\t{cls.format_key(key)} = {cls.format_value(item, indent + 1, br, 'dict')},"
                for key, item in value.items()
            )
            return f"{prefix}{{\n{body}\n{pad}}}"
        return f'"{value}"'


def _module(name: str, title: str, text: str) -> PageResult:
    return PageResult(
        text, f"lua_module_{name}.lua", (PageCandidate(f"Module:{title}"),), "Lua module updater"
    )


def _modules(section: str, tables: Mapping[str, object]) -> ExporterResult:
    return ExporterResult(
        _module(name, f"{section}/{name}", LuaFormatter.format_module(table))
        for name, table in tables.items()
    )


def _indexed_rows(table, columns: ColumnMap):
    """Export a table and its one-based Lua lookup in the same pass."""
    rows = []
    lookup = {}
    for row in table:
        rows.append(project(row, columns))
        lookup[game_id(row)] = row.rowid + 1
    return rows, lookup


class OTStatsParser(BaseParser):
    """Extract .ot file information"""

    _TC_KWARGS = {"merge_with_custom_file": True}

    def main(self, parsed_args):
        tables = {}
        for name in ("Character", "Monster"):
            stats = []
            for stat, value in self.ot[f"Metadata/{name}s/{name}.ot"]["Stats"].items():
                if value == 0:
                    continue
                translation = self.tc["stat_descriptions.csd"].get_translation(
                    tags=[stat], values=[value], full_result=True
                )
                stats.append(
                    {
                        "name": name,
                        "id": stat,
                        "value": value,
                        "stat_text": strip_keywords(self._format_tr(translation)) or "",
                    }
                )
            tables[f"{name.lower()}_stats"] = stats
        return _modules("Data tables", tables)


class MinimapIconsParser(BaseParser):
    """Extract minimap icon information"""

    _files = ["MinimapIcons.datc64"]

    def main(self, parsed_args):
        icons, lookup = _indexed_rows(self.rr["MinimapIcons.dat64"], (lua_column("Id", "id"),))
        return _modules("Minimap", {"minimap_icons": icons, "minimap_icons_lookup": lookup})


class MonsterParser(BaseParser):
    """Extract monster information"""

    _TABLES: dict[str, dict[str, ColumnMap]] = {
        "monster_types": {
            "MonsterTypes.dat64": (
                lua_column("Id", "id"),
                lua_column("Armour", "armour_multiplier", lambda v: v / 100),
                lua_column("Evasion", "evasion_multiplier", lambda v: v / 100),
                lua_column("EnergyShieldFromLife", "energy_shield_multiplier", lambda v: v / 100),
                lua_column("DamageSpread", "damage_spread", lambda v: v / 100),
            ),
        },
        "monster_resistances": {
            "MonsterResistances.dat64": (
                lua_column("Id", "id"),
                lua_column("FireNormal", "part1_fire"),
                lua_column("ColdNormal", "part1_cold"),
                lua_column("LightningNormal", "part1_lightning"),
                lua_column("ChaosNormal", "part1_chaos"),
                lua_column("FireCruel", "part2_fire"),
                lua_column("ColdCruel", "part2_cold"),
                lua_column("LightningCruel", "part2_lightning"),
                lua_column("ChaosCruel", "part2_chaos"),
                lua_column("FireMerciless", "maps_fire"),
                lua_column("ColdMerciless", "maps_cold"),
                lua_column("LightningMerciless", "maps_lightning"),
                lua_column("ChaosMerciless", "maps_chaos"),
            ),
        },
        "monster_base_stats": {
            "DefaultMonsterStats.dat64": (
                lua_column("DisplayLevel", "level", int),
                lua_column("Damage", "damage"),
                lua_column("Evasion", "evasion"),
                lua_column("Armour", "armour"),
                lua_column("Accuracy", "accuracy"),
                lua_column("Life", "life"),
                lua_column("Experience", "experience"),
                lua_column("AllyLife", "summon_life"),
            ),
        },
        "monster_map_multipliers": {
            "MonsterMapDifficulty.dat64": (
                lua_column("MapLevel", "level"),
                # stat1Key -> map_hidden_monster_life_+%_final
                lua_column("LifePercentIncrease", "life"),
                # stat2key -> map_hidden_monster_damage_+%_final
                lua_column("DamagePercentIncrease", "damage"),
            ),
            "MonsterMapBossDifficulty.dat64": (
                # stat1Key -> map_hidden_monster_life_+%_final
                lua_column("BossLifePercentIncrease", "boss_life"),
                # stat2key -> map_hidden_monster_damage_+%_final
                lua_column("BossDamagePercentIncrease", "boss_damage"),
                # stat1Key -> monster_dropped_item_quantity_+%
                lua_column("BossIncItemQuantity", "boss_item_quantity"),
                # stat2key -> monster_dropped_item_rarity_+%
                lua_column("BossIncItemRarity", "boss_item_rarity"),
            ),
        },
    }

    def main(self, parsed_args):
        tables = {name: merge_rows(self.rr, columns) for name, columns in self._TABLES.items()}
        return _modules("Monster", tables)


class MonsterPackParser(BaseParser):
    """Extract monster pack information"""

    _files = ["MonsterPacks.datc64", "MonsterPackEntries.datc64"]

    _DATA = (
        lua_column("Id", "id"),
        lua_column("Unknown1", "min_count"),
        lua_column("Unknown2", "max_count"),
        lua_column("Unknown0", "additional_count"),
        lua_column("BossMonsterCount", "boss_count"),
        lua_column("BossMonsterSpawnChance", "boss_chance"),
    )

    def main(self, parsed_args):
        entries = self._index_for("MonsterPackEntries.dat64", "MonsterPacksKey")
        packs = {}

        def monster(row):
            return {"monster_id": game_id(row), "name": row["Name"]}

        for pack in self.rr["MonsterPacks.dat64"]:
            data = project(pack, self._DATA)
            columns = pack.parent.table_columns
            data["areas"] = []
            if "WorldAreasKeys" in columns and "Data0" in columns:
                data["areas"] = [
                    {"area_id": game_id(area), "name": area["Name"], "weight": weight}
                    for area, weight in zip(pack["WorldAreasKeys"], pack["Data0"], strict=False)
                ]
            data["monsters"] = [
                monster(row)
                for entry in entries.get(pack, ())
                if (row := entry["MonsterVarietiesKey"])
            ]
            bosses = (
                pack["BossMonster_MonsterVarietiesKeys"]
                if "BossMonster_MonsterVarietiesKeys" in columns
                else ()
            )
            data["boss_monsters"] = [monster(boss) for boss in bosses]
            packs[data["id"]] = data

        text = LuaFormatter.format_module(packs, br=False)
        return ExporterResult([_module("monster_packs", "Monster_packs/data", text)])


class KeywordParser(BaseParser):
    """Extract keywords information"""

    _files = ["KeywordPopups.datc64"]
    _COLUMNS = (
        lua_column("Id", "id"),
        lua_column("Term", "title"),
        lua_column("Definition", "desc"),
    )

    def main(self, parsed_args):
        keywords, lookup = _indexed_rows(self.rr["KeywordPopups.dat64"], self._COLUMNS)
        for key, links in _KEYWORD_LINK_MAP.items():
            if key in lookup:
                keywords[lookup[key] - 1].update(links)
            else:
                console(
                    f"Links were provided for keyword '{key}', but there is no keyword with this ID",
                    msg=Msg.warning,
                )
        return _modules("Keyword", {"keywords": keywords, "keywords_lookup": lookup})


class TagsParser(BaseParser):
    """Extract tags"""

    _files = ["Tags.datc64"]

    def main(self, parsed_args):
        tags = {}
        for row in self.rr["Tags.dat64"]:
            name = row["DisplayString"]
            tags[game_id(row)] = {"name": name} if name else {}
        return _modules("Game", {"tags": tags})


class GemTagsParser(BaseParser):
    """Extract gem tags"""

    _files = ["GemTags.datc64"]

    def main(self, parsed_args):
        tags = {}
        lookup = {}
        for row in self.rr["GemTags.dat64"]:
            tag_id = game_id(row)
            name = strip_keywords(row["Name"])
            tags[tag_id] = {"id": row.rowid + 1, "tag": name}
            if row["Name"]:
                lookup[name] = tag_id
        text = LuaFormatter.format_module_group([tags, lookup], ["tags", "lookup"])
        return ExporterResult([_module("gem_tags", "Game/gem_tags", text)])


MODULES = {
    "ot": OTStatsParser,
    "minimap": MinimapIconsParser,
    "monster": MonsterParser,
    "packs": MonsterPackParser,
    "keywords": KeywordParser,
    "tags": TagsParser,
    "gemtags": GemTagsParser,
}


class LuaHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser("lua", help="Export data in Lua format")
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        commands = self.parser.add_subparsers()
        for name, builder in MODULES.items():
            command = commands.add_parser(name, help=builder.__doc__)
            self.add_default_parsers(parser=command, cls=builder, func=builder.main)
