"""PoE 2 Lua data modules, in release order."""

from PyPoE.export.render import ExporterResult
from PyPoE.wiki.columns import lua_column
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tables import MinimapIcons, MonsterPacks, MonsterTables, ObjectStats, monster
from PyPoE.wiki.lua_tables import indexed_rows as _indexed_rows
from PyPoE.wiki.lua_tables import unique_key as _unique
from PyPoE.wiki.lua_tokens import markup_to_wiki as markup_to_wiki
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.parser import BaseParser, strip_keywords

LuaFormatter = BaseParser.schema.lua


class MinimapIconsParser(MinimapIcons, BaseParser):
    pass


class OTStatsParser(ObjectStats, BaseParser):
    lowercase = True


class MonsterParser(MonsterTables, BaseParser):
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

    required = True
    life = "MonsterLife"


class MonsterPackParser(MonsterPacks, BaseParser):
    """Extract monster pack information"""

    _DATA = (
        lua_column("Id", "id"),
        lua_column("MinCount", "min_count"),
        lua_column("MaxCount", "max_count"),
        lua_column("BossCount", "boss_count"),
        lua_column("BossMonsterSpawnChance", "boss_chance"),
    )

    def _members(self, pack, entries, data, result):
        key = game_id(pack)
        # Data0 has a different cardinality. It is not a list of area weights.
        data["areas"] = [
            {"area_id": game_id(area), "name": area["Name"]}
            for area in pack["WorldAreas"]
            if game_id(area) != "NULL"
        ]
        members = []
        unresolved = []
        for position, entry in enumerate(entries, 1):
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
        result = LuaFormatter.modules({"keywords": keywords, "keywords_lookup": lookup}, "Keyword")
        result.skipped.extend(skipped)
        return result


class TagsParser(BaseParser):
    """Extract tags"""

    def main(self, parsed_args):
        tags = {}
        for row in self.rr["Tags.dat64"]:
            name = row["DisplayString"]
            tags[_unique(game_id(row), tags, "tag ID")] = {"name": name} if name else {}
        return LuaFormatter.modules({"tags": tags}, "Game")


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
        data = {"tags": tags, "lookup": lookup}
        return ExporterResult(
            [LuaFormatter.module("gem_tags", "Game/gem_tags", data, grouped=True)]
        )
