"""Build Lua data modules for the PoE Wiki."""

from __future__ import annotations

import posixpath
from collections import Counter, UserString, defaultdict
from collections.abc import Sequence
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Protocol, TypeGuard, runtime_checkable

from typing_extensions import override

from pypoe.game.formats.dat import IndexResult
from pypoe.wiki.columns import (
    Column,
    ColumnMap,
    copied,
    lua_column,
    name_of,
    positive,
    project,
    text_of,
)
from pypoe.wiki.game_id import game_id
from pypoe.wiki.lua_tables import LuaTables, project_table
from pypoe.wiki.lua_tokens import markup_to_wiki
from pypoe.wiki.poe1 import parser
from pypoe.wiki.poe1.parser import (
    as_row,
    row_field,
    row_records,
    row_text,
    row_values,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping

    from pypoe.export.options import BuilderOptions
    from pypoe.export.render import ExporterResult
    from pypoe.game.formats.dat import DatRecord
    from pypoe.game.formats.identity import GameId

LuaFormatter = parser.BaseParser.schema.lua


@runtime_checkable
class _HasRowId(Protocol):
    @property
    def rowid(self) -> object: ...


@runtime_checkable
class _Named(Protocol):
    @property
    def name(self) -> object: ...


@runtime_checkable
class _HasNameLower(Protocol):
    @property
    def name_lower(self) -> object: ...


def _is_sequence(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def _items(value: object) -> list[object]:
    return list(value) if _is_sequence(value) else []


def _ids(rows: Iterable[object]) -> list[GameId]:
    return [game_id(row) for row in rows]


def _value_at(row: object, key: str, index: int) -> object:
    values = row_field(row, key)
    if _is_sequence(values):
        return values[index]
    raise TypeError(f"Expected a sequence in {key!r}, got {type(values).__name__}")


_PAIR_SIZE = 2
_DYNAMITE_VALUE_COUNT = 2


def _integer(value: object) -> int:
    if isinstance(value, (int, float, str, bytes, bytearray)):
        return int(value)
    raise TypeError(f"Expected a number, got {type(value).__name__}")


def _stat_rows(row: object, stats: Iterable[str], **owner: object) -> Iterator[dict[str, object]]:
    """Only indexed values belong in Lua. The translation can use extra amounts.

    Yields:
        One projected stat row per stat identifier.
    """
    for i, stat in enumerate(stats):
        yield {**owner, "stat_id": stat, "value": _value_at(row, "StatValues", i)}


def _icon(value: object) -> object:
    if isinstance(value, str):
        return posixpath.basename(value.replace(".dds", ""))
    if isinstance(value, UserString):
        cleaned = value.replace(".dds", "")
        return type(cleaned)(posixpath.basename(cleaned.data))
    return value


def _monster(row: object) -> dict[str, object]:
    return {"monster_id": game_id(row), "name": row_text(row, "Name")}


def _field(path: str) -> Callable[[object], object]:
    def read(value: object) -> object:
        current: object = value
        for part in path.split("."):
            current = row_field(current, part)
        return current

    return read


def _game_id_field(key: str) -> Callable[[object], object]:
    def read(row: object) -> object:
        return game_id(row_field(row, key))

    return read


def _starts_with(prefix: str) -> Callable[[object], bool]:
    def check(value: object) -> bool:
        return isinstance(value, str) and value.startswith(prefix)

    return check


def _blight_icon(value: object) -> object:
    if isinstance(value, str):
        prefix = "Art/2DArt/UIImages/InGame/Blight/Tower Icons/Icon"
        return f"File:{value.replace(prefix, '')} tower icon.png"
    return value


def _name_lower(value: object) -> object:
    if isinstance(value, _Named) and isinstance(value.name, str):
        return value.name.lower()
    raise TypeError(f"Expected a named value, got {type(value).__name__}")


def _rowid(value: object) -> object:
    if isinstance(value, _HasRowId):
        return value.rowid
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only().rowid
    raise TypeError(f"Expected a row with a rowid, got {type(value).__name__}")


def _first_id(value: object) -> object:
    items = _items(value)
    if not items:
        raise IndexError("empty relation")
    return game_id(items[0])


def _divide_100(value: object) -> object:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value / 100
    raise TypeError(f"Expected a number, got {type(value).__name__}")


def _npc_master(value: object) -> object:
    npc = as_row(row_field(value, "Hideout_NPCsKey"))
    if npc is None:
        return None
    master = as_row(row_field(npc, "NPCMasterKey"))
    return game_id(master) if master is not None else None


def _first_mod(value: object) -> object:
    for item in _items(value):
        if item is not None:
            return game_id(item)
    raise StopIteration


def _names(value: object) -> object:
    return [row_text(item, "Name") for item in _items(value)]


def _unlock_locations(value: object) -> object:
    parts: list[str] = []
    for item in _items(value):
        location = row_text(item, "UnlockDescription")
        if not location:
            area = as_row(row_field(item, "UnlockArea"))
            if area is not None:
                location = row_text(area, "Name")
        parts.append(location or "")
    return ", ".join(parts)


def _texts(value: object) -> object:
    return [row_text(item, "Text") for item in _items(value)]


def _rowids(value: object) -> object:
    return [_rowid(item) for item in _items(value)]


def _item_classes(value: object) -> object:
    return [game_id(row_field(item, "ItemClass")) for item in _items(value)]


def _pairs(value: object) -> list[tuple[object, object]]:
    return [
        (item[0], item[1])
        for item in _items(value)
        if _is_sequence(item) and len(item) >= _PAIR_SIZE
    ]


def _row_nth(values: IndexResult, index: int) -> DatRecord:
    for i, item in enumerate(values):
        if i == index:
            return item
    raise IndexError(index)


def _name_lower_value(value: object) -> object:
    if isinstance(value, _HasNameLower):
        return value.name_lower
    raise TypeError(f"Expected a value with name_lower, got {type(value).__name__}")


def _leader_lines(text: str) -> str:
    leader = markup_to_wiki(text).splitlines()
    for i in range(1, len(leader)):
        line = leader[i]
        if line and "Pack Leader" not in line:
            bullet = "*" if line.startswith("{{c|white|") else "**"
            leader[i] = f"{bullet} {line}"
    return "\n".join(leader)


class HarvestTagHandler(parser.TagHandler):
    plain: ClassVar[tuple[str, ...]] = (
        "white",
        "rare",
        "enchanted",
        "craftingfire",
        "craftingcold",
        "craftinglightning",
        "craftingphysical",
        "craftinglife",
        "craftingdefences",
        "craftingchaos",
        "craftingattack",
        "craftingcaster",
        "craftingspeed",
        "craftingcrit",
    )


class Lua(LuaTables, parser.BaseParser):
    source_ids: ClassVar[bool] = True

    def _stat_text(
        self, stats: Sequence[str], values: Iterable[object], source: str = "stat_descriptions.csd"
    ) -> str:
        translations = self.tc[source].get_translation(stats, [_integer(v) for v in values])
        return self._format_tr(translations)

    _BESTIARY_RECIPES: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("Category", "header", text_of),
        Column("Description", "subheader", parser.process_keywords, when=bool),
        Column("Notes", "notes", when=bool),
        # 0 for all modes, 1 for normal, 2 for Ruthless.
        Column("GameMode", "game_mode"),
    )

    _BESTIARY_COMPONENTS: ClassVar[ColumnMap] = (
        *copied("Id", "MinLevel"),
        Column("BestiaryFamiliesKey", "family", name_of, when=bool),
        Column("BestiaryGroupsKey", "beast_group", name_of, when=bool),
        Column("BestiaryGenusKey", "genus", name_of, when=bool),
        Column("ModsKey", "mod_id", game_id, when=bool),
        Column(
            "BestiaryCapturableMonstersKey",
            "monster",
            _field("MonsterVarietiesKey.Name"),
            when=bool,
        ),
        Column("BeastRarity", "rarity", text_of, when=bool),
    )

    def bestiary(self, _parsed_args: BuilderOptions) -> ExporterResult:
        recipes: list[dict[str, object]] = []
        counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for row in self.rr["BestiaryRecipes.dat64"]:
            recipes.append(project(row, self._BESTIARY_RECIPES))
            counts[game_id(row)].update(
                game_id(component) for component in row_records(row, "BestiaryRecipeComponentKeys")
            )

        data: dict[str, object] = {
            "recipes": recipes,
            "components": project_table(
                self.rr, "BestiaryRecipeComponent.dat64", self._BESTIARY_COMPONENTS
            ),
            "recipe_components": [
                {"recipe_id": recipe, "component_id": component, "amount": amount}
                for recipe, components in counts.items()
                for component, amount in components.items()
            ],
        }
        return LuaFormatter.modules(data, "Bestiary", file_prefix="bestiary_")

    _BLIGHT_CRAFTING_RECIPES: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column(
            "BlightCraftingResultsKey",
            "modifier_id",
            _game_id_field("Mod"),
            when=_field("Mod"),
        ),
        Column(
            "BlightCraftingResultsKey",
            "passive_id",
            _game_id_field("PassiveSkill"),
            when=_field("PassiveSkill"),
        ),
        Column("BlightCraftingTypesKey", "type", game_id),
    )

    _BLIGHT_TOWERS: ClassVar[ColumnMap] = (
        *copied("Id", "Name", "Description"),
        Column("Tier", "tier", when=bool),
        Column("Radius", "radius"),
        Column(
            "Icon",
            "icon",
            _blight_icon,
            when=_starts_with("Art/2DArt/UIImages/InGame/Blight/Tower Icons"),
        ),
    )

    def blight(self, _parsed_args: BuilderOptions) -> ExporterResult:
        recipes: list[dict[str, object]] = []
        recipe_items: list[dict[str, object]] = []
        towers: list[dict[str, object]] = []
        for row in self.rr["BlightCraftingRecipes.dat64"]:
            recipe = project(row, self._BLIGHT_CRAFTING_RECIPES)
            recipes.append(recipe)
            for i, oil in enumerate(row_values(row, "BlightCraftingItemsKeys"), 1):
                recipe_items.append(
                    {
                        "ordinal": i,
                        "recipe_id": recipe["id"],
                        "item_id": game_id(row_field(oil, "BaseItemTypesKey")),
                    }
                )

        for row in self.rr["BlightTowers.dat64"]:
            tower = project(row, self._BLIGHT_TOWERS)
            costs = self._index_for("BlightTowersPerLevel.dat64", "BlightTowersKey")
            tower["cost"] = row_field(_row_nth(costs[row], 0), "Cost")
            towers.append(tower)
        data: dict[str, object] = {
            "blight_crafting_recipes": recipes,
            "blight_crafting_recipes_items": recipe_items,
            "blight_towers": towers,
        }
        return LuaFormatter.modules(data, "Blight")

    _DELVE_LEVEL_SCALING: ClassVar[ColumnMap] = (
        *copied("Depth", "MonsterLevel", "SulphiteCost", "DarknessResistance", "LightRadius"),
        Column("MoreMonsterLife", "monster_life"),
        Column("MoreMonsterDamage", "monster_damage"),
    )

    _DELVE_RESOURCE_PER_LEVEL: ClassVar[ColumnMap] = copied("AreaLevel", "Sulphite")

    _DELVE_UPGRADES: ClassVar[ColumnMap] = (
        Column("DelveUpgradeTypeKey", "type", _name_lower),
        Column("UpgradeLevel", "level"),
    )

    _DELVE_CRAFTING_MODIFIERS: ClassVar[ColumnMap] = (
        Column("BaseItemTypesKey", "base_item_id", game_id),
        Column("AddedModsKeys", "added_modifier_ids", _ids),
        Column("ForcedAddModsKeys", "forced_modifier_ids", _ids),
        Column("SellPrice_ModsKeys", "sell_price_modifier_ids", _ids),
        Column("ForbiddenDelveCraftingTagsKeys", "forbidden_tags", _ids),
        Column("AllowedDelveCraftingTagsKeys", "allowed_tags", _ids),
        Column("CorruptedEssenceChance", "corrupted_essence_chance"),
        Column("CanMirrorItem", "can_mirror"),
        Column("CanImproveQuality", "can_quality"),
        Column("CanRollWhiteSockets", "can_roll_white_sockets"),
        Column("HasLuckyRolls", "is_lucky"),
    )

    def delve(self, _parsed_args: BuilderOptions) -> ExporterResult:
        data: dict[str, list[dict[str, object]]] = {
            "delve_level_scaling": project_table(
                self.rr, "DelveLevelScaling.dat64", self._DELVE_LEVEL_SCALING
            ),
            "delve_resources_per_level": project_table(
                self.rr, "DelveResourcePerLevel.dat64", self._DELVE_RESOURCE_PER_LEVEL
            ),
            "delve_upgrades": [],
            "delve_upgrade_stats": [],
            "fossils": [],
            "fossil_weights": [],
        }

        for row in self.rr["DelveUpgrades.dat64"]:
            upgrade = project(row, self._DELVE_UPGRADES)
            data["delve_upgrades"].append(upgrade | {"cost": row_field(row, "Cost")})
            stats = _ids(row_records(row, "StatsKeys"))
            values = row_values(row, "StatValues")
            # Dynamite radius has a second amount with no corresponding stat.
            if stats == ["delve_dynamite_radius_+%"] and len(values) == _DYNAMITE_VALUE_COUNT:
                values = values[:1]
            for stat, value in zip(stats, values, strict=True):
                data["delve_upgrade_stats"].append(upgrade | {"id": stat, "value": value})

        for row in self.rr["DelveCraftingModifiers.dat64"]:
            item_id = game_id(row_field(row, "BaseItemTypesKey"))
            if "RandomFossilOutcome" in item_id:
                continue
            data["fossils"].append(project(row, self._DELVE_CRAFTING_MODIFIERS))
            for prefix, kind in (("NegativeWeight", "override"), ("Weight", "added")):
                weights = zip(
                    row_values(row, f"{prefix}_TagsKeys"),
                    row_values(row, f"{prefix}_Values"),
                    strict=True,
                )
                for i, (tag, weight) in enumerate(weights):
                    data["fossil_weights"].append(
                        {
                            "base_item_id": item_id,
                            "type": kind,
                            "ordinal": i,
                            "tag": game_id(tag),
                            "weight": weight,
                        }
                    )

        return LuaFormatter.modules(data, "Delve")

    _HARVEST_CRAFT_OPTIONS: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("Text", "effect_html"),
        Column("Tier", "tier", _rowid),
        Column("Description", "effect"),
        *copied("IsEnchant", "IsProportionalToStackSize"),
        # 0 for all modes, 1 for normal, 2 for Ruthless.
        Column("GameMode", "game_mode"),
    )

    def harvest(self, _parsed_args: BuilderOptions) -> ExporterResult:
        tags = HarvestTagHandler(self.rr)
        options: list[dict[str, object]] = []
        for row in self.rr["HarvestCraftOptions.dat64"]:
            option = project(row, self._HARVEST_CRAFT_OPTIONS)
            option["ordinal"] = _rowid(row)
            option["effect_html"] = self._format_description_tags(row_text(row, "Text"), tags)
            for kind, cost in _pairs(row_field(row, "Lifeforce")):
                option[f"cost_{_name_lower_value(kind)}"] = cost
            options.append(option)

        data: dict[str, object] = {"harvest_crafting_options": options}
        return LuaFormatter.modules(
            data,
            "Harvest",
            extra_pages=("Template:Harvest/cargo/%s/store_data_1",),
        )

    _HEIST_AREAS: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("WorldAreasKeys", "area_ids", _ids, when=bool),
        Column("HeistJobsKeys", "job_ids", _ids, when=bool),
        Column("Contract_BaseItemTypesKey", "contract_id", game_id),
        Column("Blueprint_BaseItemTypesKey", "blueprint_id", game_id),
        Column("ClientStringsKey", "reward_text", text_of),
    )

    _HEIST_JOBS: ClassVar[ColumnMap] = copied("Id", "Name")

    _HEIST_NPCS: ClassVar[ColumnMap] = (
        Column("MonsterVarietiesKey", "id", game_id),
        Column("Name", "name"),
        Column("HeistJobsKey", "job_id", game_id, when=bool),
        Column("Inventory", "can_equip", bool, when=bool),
    )

    def heist(self, _parsed_args: BuilderOptions) -> ExporterResult:
        areas = project_table(self.rr, "HeistAreas.dat64", self._HEIST_AREAS)
        jobs = project_table(self.rr, "HeistJobs.dat64", self._HEIST_JOBS)
        npcs: list[dict[str, object]] = []
        npc_skills: list[dict[str, object]] = []
        npc_stats: list[dict[str, object]] = []

        for row in self.rr["HeistNPCs.dat64"]:
            npc = project(row, self._HEIST_NPCS)
            npcs.append(npc)
            npc_id = npc["id"]
            npc_skills.extend(
                {
                    "npc_id": npc_id,
                    "job_id": game_id(job),
                    "level": _value_at(row, "SkillLevel_Values", i),
                }
                for i, job in enumerate(row_values(row, "SkillLevel_HeistJobsKeys"))
            )
            stats = _ids(
                row_field(item, "StatsKey") for item in row_records(row, "HeistNPCStatsKeys")
            )
            if stats:
                npc_stats.extend(_stat_rows(row, stats, npc_id=npc_id))
                npc["stat_text"] = self._stat_text(stats, row_values(row, "StatValues"))

        data: dict[str, object] = {
            "heist_areas": areas,
            "heist_jobs": jobs,
            "heist_npcs": npcs,
            "heist_npc_skills": npc_skills,
            "heist_npc_stats": npc_stats,
        }
        return LuaFormatter.modules(data, "Heist")

    _PANTHEON: ClassVar[ColumnMap] = copied("Id", "IsMajorGod")

    _PANTHEON_SOULS: ClassVar[ColumnMap] = (
        Column("WorldArea", "target_area_id", game_id),
        Column("CapturedMonster", "target_monster_id", _first_id),
        Column("CapturedVessel", "item_id", game_id),
    )

    def pantheon(self, _parsed_args: BuilderOptions) -> ExporterResult:
        pantheon: list[dict[str, object]] = []
        souls: list[dict[str, object]] = []
        stats_out: list[dict[str, object]] = []
        for row in self.rr["PantheonPanelLayout.dat64"]:
            if row_field(row, "IsDisabled"):
                continue
            god = game_id(row)
            pantheon.append(project(row, self._PANTHEON))
            for i in range(1, 5):
                stats = _ids(row_records(row, f"Effect{i}_StatsKeys"))
                if not stats:
                    continue
                values = row_values(row, f"Effect{i}_Values")
                # Slot one is the god. Later slots index the associated souls.
                soul: dict[str, object] = {}
                if i > 1:
                    soul_rows = self._index_for("PantheonSouls.dat64", "PanelLayout")[row]
                    soul = project(_row_nth(soul_rows, i - 2), self._PANTHEON_SOULS)
                soul.update(
                    id=god,
                    ordinal=i,
                    name=row_field(row, f"GodName{i}"),
                    stat_text=self._stat_text(stats, values),
                )
                souls.append(soul)
                owner = {"pantheon_id": god, "pantheon_ordinal": i}
                stats_out.extend(
                    owner | {"ordinal": j, "stat": stat, "value": value}
                    for j, (stat, value) in enumerate(zip(stats, values, strict=True), 1)
                )

        data: dict[str, object] = {
            "pantheon": pantheon,
            "pantheon_souls": souls,
            "pantheon_stats": stats_out,
        }
        return LuaFormatter.modules(data, "Pantheon")

    _SYNTHESIS_AREAS: ClassVar[ColumnMap] = (
        *copied("Id", "MinLevel", "MaxLevel", "Weight", "Name"),
        Column("SynthesisAreaSizeKey", "size", _rowid),
    )

    _SYNTHESIS_GLOBAL_MODS: ClassVar[ColumnMap] = (
        Column("ModsKey", "mod_id", game_id),
        *copied("MinLevel", "MaxLevel", "Weight"),
    )

    def synthesis(self, _parsed_args: BuilderOptions) -> ExporterResult:
        data: dict[str, object] = {
            "synthesis_areas": project_table(
                self.rr, "SynthesisAreas.dat64", self._SYNTHESIS_AREAS
            ),
            "synthesis_global_mods": project_table(
                self.rr, "SynthesisGlobalMods.dat64", self._SYNTHESIS_GLOBAL_MODS
            ),
        }

        return LuaFormatter.modules(data, "Synthesis")

    _TYPES: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("MonsterResistancesKey", "monster_resistance_id", game_id, when=bool),
        Column("Armour", "armour_multiplier", _divide_100),
        Column("Evasion", "evasion_multiplier", _divide_100),
        Column("DamageSpread", "damage_spread", _divide_100),
    )

    _RESISTANCES: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        *(
            Column(f"{element}{tier}", f"{part}_{element.lower()}")
            for tier, part in (("Normal", "part1"), ("Cruel", "part2"), ("Merciless", "maps"))
            for element in ("Fire", "Cold", "Lightning", "Chaos")
        ),
    )

    _LIFE_SCALING: ClassVar[Mapping[str, ColumnMap]] = MappingProxyType(
        {
            "MagicMonsterLifeScalingPerLevel.dat64": (lua_column("Life", "magic"),),
            "RareMonsterLifeScalingPerLevel.dat64": (lua_column("Life", "rare"),),
        }
    )

    _CRAFTING_BENCH_OPTIONS: ClassVar[ColumnMap] = (
        Column("HideoutNPCsKey", "npc", _npc_master),
        Column("Order", "ordinal"),
        # The virtual field always has two slots, even when both are empty.
        Column(
            "AddModOrEnchantment",
            "mod_id",
            _first_mod,
            when=any,
        ),
        Column("RequiredLevel", "required_level", when=positive),
        Column("Name", "name", when=bool),
        Column("ItemClasses", "item_classes", _names, when=bool),
        Column("ItemClasses", "item_classes_ids", _ids, when=bool),
        Column("Links", "links", when=positive),
        Column("SocketColours", "socket_colours", when=bool),
        Column("Sockets", "sockets", when=positive),
        Column("Description", "description", when=bool),
        # Fall back to the area name for recipes without an unlock description.
        Column(
            "RecipeIds",
            "recipe_unlock_location",
            _unlock_locations,
            when=bool,
        ),
        Column("Tier", "rank"),
        Column(
            "CraftingItemClassCategories",
            "item_class_categories",
            _texts,
            when=bool,
        ),
        Column("SortCategory", "affix_type", game_id),
    )

    def crafting_bench(self, _parsed_args: BuilderOptions) -> ExporterResult:
        options: list[dict[str, object]] = []
        costs_out: list[dict[str, object]] = []
        for row in self.rr["CraftingBenchOptions.dat64"]:
            fields = project(row, self._CRAFTING_BENCH_OPTIONS)
            fields["id"] = _rowid(row)
            options.append(fields)
            costs_out.extend(
                {"option_id": _rowid(row), "name": row_text(item, "Name"), "amount": amount}
                for item, amount in zip(
                    row_values(row, "Cost_BaseItemTypes"),
                    row_values(row, "Cost_Values"),
                    strict=True,
                )
            )

        data: dict[str, object] = {
            "crafting_bench_options": options,
            "crafting_bench_options_costs": costs_out,
        }
        return LuaFormatter.modules(data, "Crafting bench")

    _DATA: ClassVar[ColumnMap] = (
        lua_column("Id", "id"),
        lua_column("Unknown1", "min_count"),
        lua_column("Unknown2", "max_count"),
        lua_column("Unknown0", "additional_count"),
        lua_column("BossMonsterCount", "boss_count"),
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
        del result
        data["areas"] = [
            {
                "area_id": game_id(area),
                "name": row_text(area, "Name"),
                "weight": weight,
            }
            for area, weight in zip(
                row_values(pack, "WorldAreasKeys"), row_values(pack, "Data0"), strict=True
            )
        ]
        data["monsters"] = [
            _monster(row_field(entry, "MonsterVarietiesKey"))
            for entry in entries
            if row_field(entry, "MonsterVarietiesKey")
        ]
        data["boss_monsters"] = [
            _monster(boss) for boss in row_values(pack, "BossMonster_MonsterVarietiesKeys")
        ]

    @override
    def _extra_packs(self, result: ExporterResult) -> None:
        necro_data: dict[str, dict[str, object]] = {}
        for pack in self.rr["NecropolisPacks.dat64"]:
            data: dict[str, object] = {"id": game_id(pack), "name": row_field(pack, "Name")}

            description = markup_to_wiki(row_text(pack, "Description")).splitlines()
            for type_tag in self.rr["CorpseTypeTags.dat64"]:
                if row_text(type_tag, "Name") in description[0]:
                    tag_id = game_id(row_field(type_tag, "Tag"))
                    description[0] = f"{{{{moncat|{tag_id}}}}}{description[0]}"
            data["description"] = "\n* ".join(description)

            leader_text = row_text(pack, "PackLeader2")
            if leader_text:
                leader = _leader_lines(leader_text)
                if leader:
                    data["leader"] = leader

            if mod := row_field(pack, "Mod"):
                data["mod_id"] = game_id(mod)

            monster_packs = self._index_for("MonsterPacks.dat64", "NecropolisPack").get(pack)
            if monster_packs:
                data["monster_pack_ids"] = _ids(monster_packs)

            necro_data[game_id(pack)] = data

        ember_data: dict[str, dict[str, object]] = {}
        for row in self.rr["ItemisedNecropolisPacks.dat64"]:
            item = row_field(row, "Item")
            ember_data[row_text(item, "Name")] = {
                "item_id": game_id(item),
                "pack_id": game_id(row_field(row, "Pack")),
            }

        result.append(
            LuaFormatter.module("necropolis_packs", "Necropolis_packs/data", necro_data, br=False)
        )
        result.append(
            LuaFormatter.module(
                "necropolis_pack_lookup", "Necropolis_pack_lookup/data", ember_data, br=False
            )
        )

    _MERCENARY_CLASSES: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("HouseName", "house"),
        Column("Attribute", "attribute", game_id),
    )

    _MERCENARY_BUILDS: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("Class", "class_id", game_id),
        Column("Skills1", "primary_skill_ids", _rowids, when=bool),
        Column("Skills2Count", "secondary_skill_count", when=positive),
        Column("Skills2", "secondary_skill_ids", _rowids, when=bool),
        Column("Skills3Count", "tertiary_skill_count", when=positive),
        Column("Skills3", "tertiary_skill_ids", _rowids, when=bool),
        Column("Tags", "tags", _ids, when=bool),
        Column("Name", "name"),
        Column("IsInfamous", "is_infamous", when=bool),
        Column(
            "WieldableTypes",
            "weapon_class_ids",
            _item_classes,
            when=bool,
        ),
        Column("ExtraStats", "build_stat_ids", _ids, when=bool),
    )

    _MERCENARY_BUILD_EXTRA_STATS: ClassVar[ColumnMap] = (
        Column("Id", "id"),
        Column("Stat", "stat_id", game_id),
        *copied("Value1", "Value2", "Value3"),
        Column("Category", "category", game_id),
    )

    _MERCENARY_SKILLS: ClassVar[ColumnMap] = (
        Column("GrantedEffect", "skill_id", game_id),
        Column("SupportCount", "support_count", game_id),
        Column("PossibleSupports", "support_ids", _ids, when=bool),
        *copied("Name", "Description"),
        Column("SkillFamily", "family", game_id, when=bool),
        Column("HouseIcon", "icon", _icon, when=bool),
    )

    _MERCENARY_SUPPORTS: ClassVar[ColumnMap] = (
        *copied("Id", "Name"),
        Column("SupportFamily", "family", game_id, when=bool),
        Column("GemIcon", "icon", _icon, when=bool),
        Column("Tier", "tier"),
    )

    def mercenaries(self, parsed_args: BuilderOptions) -> ExporterResult:
        self._image_init(parsed_args)
        files: defaultdict[str, list[tuple[str, str]]] = defaultdict(list)

        def icon(role: str, row: object, fields: dict[str, object], column: str) -> None:
            if not row_field(row, column):
                return
            path = row_field(row, column)
            if not isinstance(path, str):
                raise TypeError(f"Expected a path in {column!r}, got {type(path).__name__}")
            data = self.file_system.get_file(path) if parsed_args.store_images else None
            name = str(fields["icon"]) + f" mercenary {role} icon"
            files[role + "s"].append((name + ".png", path))
            if data is not None:
                self._write_dds(
                    data=data,
                    out_path=str(Path(self._img_path) / (name + ".dds")),
                    parsed_args=parsed_args,
                )

        classes = project_table(self.rr, "MercenaryClasses.dat64", self._MERCENARY_CLASSES)
        builds = project_table(self.rr, "MercenaryBuilds.dat64", self._MERCENARY_BUILDS)
        build_stats = project_table(
            self.rr,
            "MercenaryBuildExtraStats.dat64",
            self._MERCENARY_BUILD_EXTRA_STATS,
        )
        skills: list[dict[str, object]] = []
        supports: list[dict[str, object]] = []
        support_stats: list[dict[str, object]] = []

        for row in self.rr["MercenarySkills.dat64"]:
            skill = project(row, self._MERCENARY_SKILLS)
            skill["id"] = _rowid(row)
            skills.append(skill)
            icon("skill", row, skill, "HouseIcon")

        for row in self.rr["MercenarySupports.dat64"]:
            support = project(row, self._MERCENARY_SUPPORTS)
            supports.append(support)
            if stats := _ids(row_records(row, "Stats")):
                support_stats.extend(_stat_rows(row, stats, support_id=game_id(row)))
                support["stat_text"] = self._stat_text(
                    stats,
                    row_values(row, "StatValues"),
                    "mercenary_support_stat_descriptions.csd",
                )
            icon("support", row, support, "GemIcon")

        data: dict[str, object] = {
            "classes": classes,
            "builds": builds,
            "build_stats": build_stats,
            "skills": skills,
            "supports": supports,
            "support_stats": support_stats,
        }
        return LuaFormatter.modules(
            data,
            "Mercenaries",
            file_prefix="mercenaries_",
            files=files,
            extra_pages=("Template:Mercenaries/cargo/%s/store_data_1",),
        )
