"""PoE 2 Lua data modules, in release order."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, ClassVar, TypeGuard

from typing_extensions import override

from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.wiki.columns import ColumnMap, lua_column
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tables import LuaTables
from PyPoE.wiki.lua_tables import indexed_rows as _indexed_rows
from PyPoE.wiki.lua_tables import unique_key as _unique
from PyPoE.wiki.lua_tokens import markup_to_wiki as markup_to_wiki
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.parser import BaseParser, strip_keywords

if TYPE_CHECKING:
    from PyPoE.export.options import BuilderOptions

LuaFormatter = BaseParser.schema.lua


def _scale(value: object) -> object:
    if not isinstance(value, (int, float)):
        msg = f"Expected a number, got {type(value).__name__}"
        raise TypeError(msg)
    return value / 100


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _resistance_ids(value: object) -> list[object]:
    if not isinstance(value, IndexResult) and not _is_list(value):
        msg = f"Expected monster resistances, got {type(value).__name__}"
        raise TypeError(msg)
    return [game_id(row) for row in _rows(value)]


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _field(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    return None


def _rows(value: object) -> list[object]:
    if isinstance(value, (list, IndexResult)):
        return [*value]
    return []


def _monster(row: object) -> dict[str, object]:
    return {"monster_id": game_id(row), "name": _field(row, "Name")}


_RENAMED_KEYWORDS = {
    "HitDamage": ("Hit", "Hit Damage"),
    "SurpassChance": ("Surpassing", "Surpassing Chance"),
}


class Lua(LuaTables, BaseParser):
    lowercase: ClassVar[bool] = True
    _TYPES: ClassVar[ColumnMap] = (
        lua_column("Id", "id"),
        lua_column("Armour", "armour_multiplier", _scale),
        lua_column("Evasion", "evasion_multiplier", _scale),
        lua_column("EnergyShieldFromLife", "energy_shield_multiplier", _scale),
        lua_column("DamageSpread", "damage_spread", _scale),
        lua_column("MonsterResistances", "monster_resistance_ids", _resistance_ids),
    )

    _RESISTANCES: ClassVar[ColumnMap] = (
        lua_column("Id", "id"),
        # PoE 2 has numbered lists, not the PoE 1 scalar difficulty columns.
        *(
            lua_column(f"{element}{i}", f"{element.lower()}{i}")
            for element in ("Fire", "Cold", "Lightning", "Chaos")
            for i in range(1, 6)
        ),
    )

    required: ClassVar[bool] = True
    life: ClassVar[str] = "MonsterLife"

    _DATA: ClassVar[ColumnMap] = (
        lua_column("Id", "id"),
        lua_column("MinCount", "min_count"),
        lua_column("MaxCount", "max_count"),
        lua_column("BossCount", "boss_count"),
        lua_column("BossMonsterSpawnChance", "boss_chance"),
    )

    @override
    def _members(
        self,
        pack: object,
        entries: Iterable[object],
        data: dict[str, object],
        result: ExporterResult,
    ) -> None:
        key = game_id(pack)
        # Data0 has a different cardinality. It is not a list of area weights.
        data["areas"] = [
            {"area_id": game_id(area), "name": _field(area, "Name")}
            for area in _rows(_field(pack, "WorldAreas"))
            if game_id(area) != "NULL"
        ]
        members: list[dict[str, object]] = []
        unresolved: list[dict[str, object]] = []
        for position, entry in enumerate(entries, 1):
            row = _field(entry, "MonsterVarietiesKey")
            if row is None:
                # No ID to resolve. Preserve source order and weight separately
                # so consumers never treat the entry as a real monster.
                unresolved.append(
                    {
                        "position": position,
                        "entry_id": game_id(entry),
                        "weight": _field(entry, "Weight"),
                    }
                )
                result.skipped.append((key, f"Missing monster in pack entry {game_id(entry)}"))
            else:
                members.append({**_monster(row), "weight": _field(entry, "Weight")})
        data["monsters"] = members
        if unresolved:
            data["unresolved_monsters"] = unresolved
        data["boss_monsters"] = [_monster(boss) for boss in _rows(_field(pack, "BossMonsters"))]
        additional = [_monster(row) for row in _rows(_field(pack, "AdditionalMonsters"))]
        counts = _rows(_field(pack, "AdditionalCounts"))
        if len(additional) != len(counts):
            data["unpaired_additional_counts"] = counts
            result.skipped.append(
                (key, "Mismatched additional monster counts. Stored without pairing.")
            )
        else:
            for member, count in zip(additional, counts, strict=True):
                member["count"] = count
        data["additional_monsters"] = additional

    _COLUMNS: ClassVar[ColumnMap] = (
        lua_column("Id", "id"),
        lua_column("Term", "title"),
        lua_column("Definition", "desc"),
    )

    def keywords(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        keywords, lookup = _indexed_rows(self.rr["KeywordPopups.dat64"], self._COLUMNS)
        skipped: list[tuple[str, str]] = []
        for key, links in _KEYWORD_LINK_MAP.items():
            # Use a replacement only if the legacy ID is absent and the actual
            # English glossary term agrees. Never manufacture an alias row.
            lookup_key = key
            if key not in lookup and key in _RENAMED_KEYWORDS:
                new, term = _RENAMED_KEYWORDS[key]
                if new in lookup and keywords[lookup[new] - 1].get("title") == term:
                    lookup_key = new
            if lookup_key in lookup:
                keywords[lookup[lookup_key] - 1].update(links)
            else:
                skipped.append((key, "Keyword link has no matching client ID"))
        result = LuaFormatter.modules({"keywords": keywords, "keywords_lookup": lookup}, "Keyword")
        result.skipped.extend(skipped)
        return result

    def tags(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        tags: dict[str, dict[str, object]] = {}
        for row in self.rr["Tags.dat64"]:
            name = row["DisplayString"]
            tags[_unique(game_id(row), tags, "tag ID")] = {"name": name} if name else {}
        return LuaFormatter.modules({"tags": tags}, "Game")

    def gemtags(self, parsed_args: BuilderOptions) -> ExporterResult:
        del parsed_args
        tags: dict[str, dict[str, object]] = {}
        lookup: dict[str, str] = {}
        for row in self.rr["GemTags.dat64"]:
            tag_id = _unique(game_id(row), tags, "gem tag ID")
            name = strip_keywords(str(row["Name"]))
            tags[tag_id] = {"id": row.rowid + 1, "tag": name}
            if row["Name"]:
                lookup[_unique(name, lookup, "gem tag label")] = tag_id
        data = {"tags": tags, "lookup": lookup}
        return ExporterResult(
            [LuaFormatter.module("gem_tags", "Game/gem_tags", data, grouped=True)]
        )
