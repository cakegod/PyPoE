"""PoE 2 Lua data modules, in release order."""

from collections.abc import Mapping

from PyPoE.wiki.columns import ColumnMap, lua_column, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tables import OT_NAMES, monster_tables, ot_stats
from PyPoE.wiki.lua_tokens import markup_to_wiki as markup_to_wiki
from PyPoE.wiki.lua_tokens import module_key, module_string
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.page_results import ExporterResult, PageCandidate, PageResult
from PyPoE.wiki.poe2.parser import BaseParser, strip_keywords


class LuaFormatter:
    @classmethod
    def format_module(cls, data, br=True):
        return f"local data = {cls.format_value(data, 1, br)}\nreturn data"

    @classmethod
    def format_module_group(cls, data, parts):
        lines = ["local data = {}"]
        for index, name in enumerate(parts):
            lines.append(f"data.{name} = {cls.format_value(data[index], 1)}")
        return "\n".join([*lines, "return data"])

    @staticmethod
    def format_key(key):
        return module_key(key, "'")

    @classmethod
    def format_value(cls, value, indent, br=True, prev=None):
        """Keep list items indented and dictionary values on the same line as their key."""
        pad = "\t" * (indent - 1)
        prefix = pad if prev == "list" else ""
        if isinstance(value, bool):
            return prefix + str(value).lower()
        if isinstance(value, (int, float)):
            return prefix + str(value)
        if isinstance(value, str):
            return prefix + module_string(value, "'", br=br)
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
    return PageResult(text, f"lua_module_{name}.lua", (PageCandidate(f"Module:{title}"),))


def _modules(section: str, tables: Mapping[str, object]) -> ExporterResult:
    return ExporterResult(
        _module(name, f"{section}/{name}", LuaFormatter.format_module(table))
        for name, table in tables.items()
    )


def _unique(key: str, lookup: Mapping, label: str) -> str:
    if not key.strip() or key in lookup:
        raise ValueError(f"Empty or duplicate {label}: {key!r}")
    return key


def _indexed_rows(table, columns: ColumnMap):
    """Export a table and its one-based Lua lookup in the same pass."""
    rows = []
    lookup = {}
    for row in table:
        rows.append(project(row, columns, required=True))
        lookup[_unique(game_id(row), lookup, "lookup ID")] = len(rows)
    return rows, lookup


class OTStatsParser(BaseParser):
    """Extract .ot file information"""

    _merge_custom_translations = True

    def main(self, parsed_args):
        tables = {
            f"{name.lower()}_stats": ot_stats(self, name, strip_keywords) for name in OT_NAMES
        }
        return _modules("Data tables", tables)


class MinimapIconsParser(BaseParser):
    """Extract minimap icon information"""

    def main(self, parsed_args):
        icons, lookup = _indexed_rows(self.rr["MinimapIcons.dat64"], (lua_column("Id", "id"),))
        return _modules("Minimap", {"minimap_icons": icons, "minimap_icons_lookup": lookup})


class MonsterParser(BaseParser):
    """Extract monster information"""

    _TYPES = (
        lua_column("Id", "id"),
        lua_column("Armour", "armour_multiplier", lambda v: v / 100),
        lua_column("Evasion", "evasion_multiplier", lambda v: v / 100),
        lua_column("EnergyShieldFromLife", "energy_shield_multiplier", lambda v: v / 100),
        lua_column("DamageSpread", "damage_spread", lambda v: v / 100),
        lua_column("MonsterResistances", "monster_resistance_ids", lambda v: list(map(game_id, v))),
    )

    _RESISTANCES = (
        lua_column("Id", "id"),
        # PoE 2 has numbered lists, not the PoE 1 scalar difficulty columns.
        *(
            lua_column(f"{element}{i}", f"{element.lower()}{i}")
            for element in ("Fire", "Cold", "Lightning", "Chaos")
            for i in range(1, 6)
        ),
    )

    _BASE_STATS = (
        lua_column("DisplayLevel", "level", int),
        lua_column("Damage", "damage"),
        lua_column("Evasion", "evasion"),
        lua_column("Armour", "armour"),
        lua_column("Accuracy", "accuracy"),
        lua_column("MonsterLife", "life"),
        lua_column("Experience", "experience"),
        lua_column("AllyLife", "summon_life"),
    )

    def main(self, parsed_args):
        tables = monster_tables(
            self.rr,
            types=self._TYPES,
            resistances=self._RESISTANCES,
            base_stats=self._BASE_STATS,
            required=True,
        )
        return _modules("Monster", tables)


class MonsterPackParser(BaseParser):
    """Extract monster pack information"""

    _DATA = (
        lua_column("Id", "id"),
        lua_column("MinCount", "min_count"),
        lua_column("MaxCount", "max_count"),
        lua_column("BossCount", "boss_count"),
        lua_column("BossMonsterSpawnChance", "boss_chance"),
    )

    def main(self, parsed_args):
        entries = self._index_for("MonsterPackEntries.dat64", "MonsterPacksKey")
        result = ExporterResult()
        packs = {}

        def monster(row):
            return {"monster_id": game_id(row), "name": row["Name"]}

        for pack in self.rr["MonsterPacks.dat64"]:
            key = _unique(game_id(pack), packs, "monster pack ID")
            data = project(pack, self._DATA, required=True)
            # Data0 has a different cardinality. It is not a list of area weights.
            data["areas"] = [
                {"area_id": game_id(area), "name": area["Name"]}
                for area in pack["WorldAreas"]
                if game_id(area) != "NULL"
            ]
            members = []
            unresolved = []
            for position, entry in enumerate(entries.get(pack, ()), 1):
                row = entry["MonsterVarietiesKey"]
                if row is None:
                    # No ID to resolve. Preserve source order and weight separately
                    # so consumers never treat the entry as a real monster.
                    unresolved.append(
                        {
                            "position": position,
                            "entry_id": game_id(entry),
                            "weight": entry["Weight"],
                        }
                    )
                    result.skipped.append((key, f"Missing monster in pack entry {game_id(entry)}"))
                else:
                    members.append({**monster(row), "weight": entry["Weight"]})
            data["monsters"] = members
            if unresolved:
                data["unresolved_monsters"] = unresolved
            data["boss_monsters"] = [monster(boss) for boss in pack["BossMonsters"]]
            additional = [monster(row) for row in pack["AdditionalMonsters"]]
            counts = pack["AdditionalCounts"]
            if len(additional) != len(counts):
                data["unpaired_additional_counts"] = counts
                result.skipped.append(
                    (key, "Mismatched additional monster counts. Stored without pairing.")
                )
            else:
                for member, count in zip(additional, counts, strict=True):
                    member["count"] = count
            data["additional_monsters"] = additional
            packs[key] = data

        text = LuaFormatter.format_module(packs, br=False)
        result.append(_module("monster_packs", "Monster_packs/data", text))
        return result


_RENAMED_KEYWORDS = {
    "HitDamage": ("Hit", "Hit Damage"),
    "SurpassChance": ("Surpassing", "Surpassing Chance"),
}


class KeywordParser(BaseParser):
    """Extract keywords information"""

    _COLUMNS = (
        lua_column("Id", "id"),
        lua_column("Term", "title"),
        lua_column("Definition", "desc"),
    )

    def main(self, parsed_args):
        keywords, lookup = _indexed_rows(self.rr["KeywordPopups.dat64"], self._COLUMNS)
        skipped = []
        for key, links in _KEYWORD_LINK_MAP.items():
            # Use a replacement only if the legacy ID is absent and the actual
            # English glossary term agrees. Never manufacture an alias row.
            if key not in lookup and key in _RENAMED_KEYWORDS:
                new, term = _RENAMED_KEYWORDS[key]
                if new in lookup and keywords[lookup[new] - 1].get("title") == term:
                    key = new
            if key in lookup:
                keywords[lookup[key] - 1].update(links)
            else:
                skipped.append((key, "Keyword link has no matching client ID"))
        result = _modules("Keyword", {"keywords": keywords, "keywords_lookup": lookup})
        result.skipped.extend(skipped)
        return result


class TagsParser(BaseParser):
    """Extract tags"""

    def main(self, parsed_args):
        tags = {}
        for row in self.rr["Tags.dat64"]:
            name = row["DisplayString"]
            tags[_unique(game_id(row), tags, "tag ID")] = {"name": name} if name else {}
        return _modules("Game", {"tags": tags})


class GemTagsParser(BaseParser):
    """Extract gem tags"""

    def main(self, parsed_args):
        tags = {}
        lookup = {}
        for row in self.rr["GemTags.dat64"]:
            tag_id = _unique(game_id(row), tags, "gem tag ID")
            name = strip_keywords(row["Name"])
            tags[tag_id] = {"id": row.rowid + 1, "tag": name}
            if row["Name"]:
                lookup[_unique(name, lookup, "gem tag label")] = tag_id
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
