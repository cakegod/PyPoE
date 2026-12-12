"""Wiki lua exporter

This small script reads the data from quest rewards and exports it to a lua
table for use on the unofficial Path of Exile wiki located at:
https://poe2wiki.net
"""

from collections import OrderedDict
from typing import TypedDict

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.columns import ColumnMap, lua_column, merge_rows, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tokens import lua_format_value as lua_format_value
from PyPoE.wiki.lua_tokens import markup_to_wiki as markup_to_wiki
from PyPoE.wiki.poe2.parser import _KEYWORD_LINK_MAP, BaseParser, strip_keywords
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult

__all__ = ["LuaHandler"]


class LuaFormatter:
    @classmethod
    def format_module(self, data, indent=0, br=True):
        out = []
        out.append("local data = %s" % self.format_value(data, indent=indent + 1, br=br))
        out.append("\n")
        out.append("return data")

        return "".join(out)

    @classmethod
    def format_module_group(self, data, parts, indent=0, br=True):
        out = []
        out.append("local data = {}")
        out.append("\n")
        for i, p in enumerate(parts):
            part_data = data[i]
            out.append("data.%s = %s" % (p, self.format_value(part_data, indent=indent + 1, br=br)))
            out.append("\n")
        out.append("return data")

        return "".join(out)

    @classmethod
    def format_key(self, key):
        if not isinstance(key, str):
            key = str(key)

        if not key.isidentifier():
            return "['%s']" % key

        return key

    @classmethod
    def format_value(self, value, indent=2, br=True, prev=None):
        if isinstance(value, (int, float)):
            s = str(value)
            if prev == "list":
                s = ("\t" * (indent - 1)) + s
            if isinstance(value, bool):
                return s.lower()
            return s

        elif isinstance(value, (tuple, set, list)):
            values = []
            for v in value:
                values.append(self.format_value(v, indent=indent + 1, br=br, prev="list"))
            if prev == "list":
                return "%s{\n%s\n%s}" % (
                    "\t" * (indent - 1),
                    ",\n".join(values),
                    "\t" * (indent - 1),
                )
            else:
                return "{\n%s\n%s}" % (",\n".join(values), "\t" * (indent - 1))

        elif isinstance(value, dict):
            if not value:
                return "{}"
            values = []
            fmt = "%s%%s = %%s," % ("\t" * indent)
            for k, v in value.items():
                values.append(
                    fmt
                    % (
                        self.format_key(k),
                        self.format_value(v, indent=indent + 1, br=br, prev="dict"),
                    )
                )
            if prev == "dict":
                fmt = "{\n%%s\n%(indent)s}" % {
                    "indent": "\t" * (indent - 1),
                }
            else:
                fmt = "%(indent)s{\n%%s\n%(indent)s}" % {
                    "indent": "\t" * (indent - 1),
                }
            return fmt % "\n".join(values)

        elif isinstance(value, str):
            s = "'%s'" % value.replace("'", "\\'").replace("\n", "<br>" if br else "\\n").replace(
                "\r", ""
            )
            if prev == "list":
                s = ("\t" * (indent - 1)) + s
            return s
        else:
            return '"%s"' % value


class LuaHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser("lua", help="Export various datas in Lua format")
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        lua_sub = self.parser.add_subparsers()

        parser = lua_sub.add_parser(
            "ot",
            help="Extract .ot file information",
        )
        self.add_default_parsers(
            parser=parser,
            cls=OTStatsParser,
            func=OTStatsParser.main,
        )

        parser = lua_sub.add_parser(
            "minimap",
            help="Extract minimap icon information",
        )
        self.add_default_parsers(
            parser=parser,
            cls=MinimapIconsParser,
            func=MinimapIconsParser.main,
        )

        parser = lua_sub.add_parser(
            "monster",
            help="Extract monster information",
        )
        self.add_default_parsers(
            parser=parser,
            cls=MonsterParser,
            func=MonsterParser.main,
        )

        parser = lua_sub.add_parser(
            "packs",
            help="Extract monster pack information",
        )
        self.add_default_parsers(
            parser=parser,
            cls=MonsterPackParser,
            func=MonsterPackParser.main,
        )

        parser = lua_sub.add_parser(
            "keywords",
            help="Extract keywords information",
        )
        self.add_default_parsers(
            parser=parser,
            cls=KeywordParser,
            func=KeywordParser.main,
        )

        parser = lua_sub.add_parser(
            "tags",
            help="Extract tags",
        )
        self.add_default_parsers(
            parser=parser,
            cls=TagsParser,
            func=TagsParser.main,
        )

        parser = lua_sub.add_parser(
            "gemtags",
            help="Extract gem tags",
        )
        self.add_default_parsers(
            parser=parser,
            cls=GemTagsParser,
            func=GemTagsParser.main,
        )


class OTStatsParser(BaseParser):
    _DATA = (
        {
            "src": "Metadata/Characters/Character.ot",
            "fn": "Character",
        },
        {
            "src": "Metadata/Monsters/Monster.ot",
            "fn": "Monster",
        },
    )

    _TC_KWARGS = {
        "merge_with_custom_file": True,
    }

    def main(self, parsed_args):
        r = ExporterResult()
        for data in self._DATA:
            stats = []

            ot = self.ot[data["src"]]

            for stat, value in ot["Stats"].items():
                # Stats that are zero effectively do not exist, so might as well
                # skip them
                if value == 0:
                    continue

                txt = self._format_tr(
                    self.tc["stat_descriptions.csd"].get_translation(
                        tags=[
                            stat,
                        ],
                        values=[
                            value,
                        ],
                        full_result=True,
                    )
                )

                stats.append(
                    OrderedDict(
                        (
                            ("name", data["fn"]),
                            ("id", stat),
                            ("value", value),
                            ("stat_text", strip_keywords(txt) or ""),
                        )
                    )
                )

            r.add_result(
                text=LuaFormatter.format_module(stats),
                out_file="lua_module_%s_stats.lua" % data["fn"].lower(),
                wiki_page=[
                    {
                        "page": "Module:Data tables/%s_stats" % data["fn"].lower(),
                        "condition": None,
                    }
                ],
                wiki_message="Lua module updater",
            )

        return r


class MinimapIconsParser(BaseParser):
    _files = [
        "MinimapIcons.datc64",
    ]

    _COPY_KEYS_MINIMAP_ICONS = (lua_column("Id", "id"),)

    def main(self, parsed_args):
        minimap_icons: list[dict[str, object]] = []
        minimap_icons_lookup = OrderedDict()

        for row in self.rr["MinimapIcons.dat64"]:
            minimap_icons.append(project(row, self._COPY_KEYS_MINIMAP_ICONS))

            # Lua starts offsets at 1
            minimap_icons_lookup[game_id(row)] = row.rowid + 1

        r = ExporterResult()
        for k in ("minimap_icons", "minimap_icons_lookup"):
            r.add_result(
                text=LuaFormatter.format_module(locals()[k]),
                out_file="lua_module_%s.lua" % k,
                wiki_page=[
                    {
                        "page": "Module:Minimap/%s" % k,
                        "condition": None,
                    }
                ],
                wiki_message="Lua module updater",
            )

        return r


class MonsterTableDefinition(TypedDict):
    key: str
    file: str
    data: ColumnMap


class MonsterParser(BaseParser):
    _DATA: tuple[MonsterTableDefinition, ...] = (
        {
            "key": "monster_types",
            "file": "MonsterTypes.dat64",
            "data": (
                lua_column("Id", "id"),
                # Deprecated in 3.19
                # ('TagsKeys', {
                #     'key': 'tags',
                #     'value': lambda v: ', '.join([r['Id'] for r in v]),
                # }),
                lua_column("Armour", "armour_multiplier", lambda v: v / 100),
                lua_column("Evasion", "evasion_multiplier", lambda v: v / 100),
                lua_column("EnergyShieldFromLife", "energy_shield_multiplier", lambda v: v / 100),
                lua_column("DamageSpread", "damage_spread", lambda v: v / 100),
            ),
        },
        {
            "key": "monster_resistances",
            "file": "MonsterResistances.dat64",
            "data": (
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
        {
            "key": "monster_base_stats",
            "file": "DefaultMonsterStats.dat64",
            "data": (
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
    )

    _ENUM_DATA = {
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
        # Magic/RareMonsterLifeScalingPerLevel are absent in 0.5.5.10.
    }

    def main(self, parsed_args):
        data: dict[str, object] = {}
        for definition in self._DATA:
            rows_copy: list[dict[str, object]] = []
            data[definition["key"]] = rows_copy
            for row in self.rr[definition["file"]]:
                rows_copy.append(project(row, definition["data"]))

        for key, tables in self._ENUM_DATA.items():
            data[key] = merge_rows(self.rr, tables)

        r = ExporterResult()
        for key, v in data.items():
            r.add_result(
                text=LuaFormatter.format_module(v),
                out_file="lua_module_%s.lua" % key,
                wiki_page=[
                    {
                        "page": "Module:Monster/%s" % key,
                        "condition": None,
                    }
                ],
                wiki_message="Lua module updater",
            )

        return r


class MonsterPackParser(BaseParser):
    _files = [
        "MonsterPacks.datc64",
        "MonsterPackEntries.datc64",
    ]

    _DATA = (
        lua_column("Id", "id"),
        lua_column("Unknown1", "min_count"),
        lua_column("Unknown2", "max_count"),
        lua_column("Unknown0", "additional_count"),
        lua_column("BossMonsterCount", "boss_count"),
        lua_column("BossMonsterSpawnChance", "boss_chance"),
    )

    def main(self, parsed_args):
        if "MonsterPacksKey" not in self.rr["MonsterPackEntries.dat64"].index:
            self.rr["MonsterPackEntries.dat64"].build_index("MonsterPacksKey")
        monsterpack_data = {}

        def monster(m):
            return {"monster_id": game_id(m), "name": m["Name"]}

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
                monster(entry["MonsterVarietiesKey"])
                for entry in self.rr["MonsterPackEntries.dat64"]
                .index["MonsterPacksKey"]
                .get(pack, [])
                if entry["MonsterVarietiesKey"]
            ]
            data["boss_monsters"] = []
            if "BossMonster_MonsterVarietiesKeys" in columns:
                data["boss_monsters"] = [
                    monster(boss) for boss in pack["BossMonster_MonsterVarietiesKeys"]
                ]
            monsterpack_data[data["id"]] = data

        # NecropolisPacks and ItemisedNecropolisPacks are absent in PoE 2.
        # The current patch only has the regular monster-pack tables.
        r = ExporterResult()
        r.add_result(
            text=LuaFormatter.format_module(monsterpack_data, br=False),
            out_file="lua_module_monster_packs.lua",
            wiki_page=[
                {
                    "page": "Module:Monster_packs/data",
                    "condition": None,
                }
            ],
            wiki_message="Lua module updater",
        )

        return r


class KeywordParser(BaseParser):
    _files = [
        "KeywordPopups.datc64",
    ]

    _COPY_KEYS_KEYWORDS = (
        lua_column("Id", "id"),
        lua_column("Term", "title"),
        lua_column("Definition", "desc"),
    )

    def main(self, parsed_args):
        keywords: list[dict[str, object]] = []
        keywords_lookup = OrderedDict()

        for row in self.rr["KeywordPopups.dat64"]:
            keywords.append(project(row, self._COPY_KEYS_KEYWORDS))

            # Lua starts offsets at 1
            keywords_lookup[game_id(row)] = row.rowid + 1

        # Add links
        for key, values in _KEYWORD_LINK_MAP.items():
            if key not in keywords_lookup:
                console(
                    f"Links were provided for keyword '{key}', but there is no keyword with this ID",
                    msg=Msg.warning,
                )
                continue

            row = keywords_lookup[key] - 1

            for k, v in values.items():
                if isinstance(v, list):
                    keywords[row][k] = []
                    for val in v:
                        keywords[row][k].append(val)
                else:
                    keywords[row][k] = v

        r = ExporterResult()
        for k in ("keywords", "keywords_lookup"):
            r.add_result(
                text=LuaFormatter.format_module(locals()[k]),
                out_file="lua_module_%s.lua" % k,
                wiki_page=[
                    {
                        "page": "Module:Keyword/%s" % k,
                        "condition": None,
                    }
                ],
                wiki_message="Lua module updater",
            )

        return r


class TagsParser(BaseParser):
    _files = [
        "Tags.datc64",
    ]

    def main(self, parsed_args):
        tags = OrderedDict()

        for row in self.rr["Tags.dat64"]:
            tags[game_id(row)] = {}
            if row["DisplayString"]:
                tags[game_id(row)]["name"] = row["DisplayString"]

        r = ExporterResult()
        for k in ("tags",):
            r.add_result(
                text=LuaFormatter.format_module(locals()[k]),
                out_file="lua_module_%s.lua" % k,
                wiki_page=[
                    {
                        "page": "Module:Game/%s" % k,
                        "condition": None,
                    }
                ],
                wiki_message="Lua module updater",
            )

        return r


class GemTagsParser(BaseParser):
    _files = [
        "GemTags.datc64",
    ]

    def main(self, parsed_args):
        gem_tags = OrderedDict()
        gem_tags_lookup = OrderedDict()

        for row in self.rr["GemTags.dat64"]:
            gem_tags[game_id(row)] = {}
            gem_tags[game_id(row)]["id"] = row.rowid + 1  # Lua starts offsets at 1
            gem_tags[game_id(row)]["tag"] = strip_keywords(row["Name"])

            if row["Name"]:
                gem_tags_lookup[strip_keywords(row["Name"])] = game_id(row)

        data = [gem_tags, gem_tags_lookup]
        parts = ["tags", "lookup"]
        r = ExporterResult()
        r.add_result(
            text=LuaFormatter.format_module_group(data, parts),
            out_file="lua_module_gem_tags.lua",
            wiki_page=[
                {
                    "page": "Module:Game/gem_tags",
                    "condition": None,
                }
            ],
            wiki_message="Lua module updater",
        )

        return r
