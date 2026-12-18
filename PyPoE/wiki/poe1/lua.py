"""Build Lua data modules for the PoE Wiki."""

import os
import posixpath
from collections import Counter, defaultdict

from PyPoE.wiki.columns import Column, copied, lua_column, name_of, positive, project, text_of
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tables import (
    LuaTables,
    monster,
    project_table,
)
from PyPoE.wiki.lua_tokens import markup_to_wiki as markup_to_wiki
from PyPoE.wiki.poe1 import parser

LuaFormatter = parser.BaseParser.schema.lua


def _ids(rows):
    return [game_id(row) for row in rows]


def _stat_rows(row, stats, **owner):
    """Only indexed values belong in Lua. The translation can use extra amounts."""
    for i, stat in enumerate(stats):
        yield {**owner, "stat_id": stat, "value": row["StatValues"][i]}


def _icon(path):
    return posixpath.basename(path.replace(".dds", ""))


def _blight_result(key, target):
    return Column(
        "BlightCraftingResultsKey", target, lambda row: game_id(row[key]), when=lambda row: row[key]
    )


def _tags(rows):
    return [game_id(r["TagsKey"]) for r in rows]


class HarvestTagHandler(parser.TagHandler):
    plain = tuple(
        [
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
        ]
    )


class Lua(LuaTables, parser.BaseParser):
    source_ids = True

    def _stat_text(self, stats, values, source="stat_descriptions.csd"):
        translations = self.tc[source].get_translation(stats, [int(v) for v in values])
        return self._format_tr(translations)

    _BESTIARY_RECIPES = (
        Column("Id", "id"),
        Column("Category", "header", text_of),
        Column("Description", "subheader", parser.process_keywords, when=bool),
        Column("Notes", "notes", when=bool),
        # 0 for all modes, 1 for normal, 2 for Ruthless.
        Column("GameMode", "game_mode"),
    )

    _BESTIARY_COMPONENTS = (
        *copied("Id", "MinLevel"),
        Column("BestiaryFamiliesKey", "family", name_of, when=bool),
        Column("BestiaryGroupsKey", "beast_group", name_of, when=bool),
        Column("BestiaryGenusKey", "genus", name_of, when=bool),
        Column("ModsKey", "mod_id", game_id, when=bool),
        Column(
            "BestiaryCapturableMonstersKey",
            "monster",
            lambda v: v["MonsterVarietiesKey"]["Name"],
            when=bool,
        ),
        Column("BeastRarity", "rarity", text_of, when=bool),
    )

    def bestiary(self, parsed_args):
        recipes = []
        counts = defaultdict(Counter)
        for row in self.rr["BestiaryRecipes.dat64"]:
            recipes.append(project(row, self._BESTIARY_RECIPES))
            counts[game_id(row)].update(map(game_id, row["BestiaryRecipeComponentKeys"]))

        data = {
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

    _BLIGHT_CRAFTING_RECIPES = (
        Column("Id", "id"),
        _blight_result("Mod", "modifier_id"),
        _blight_result("PassiveSkill", "passive_id"),
        Column("BlightCraftingTypesKey", "type", game_id),
    )

    _BLIGHT_TOWERS = (
        *copied("Id", "Name", "Description"),
        Column("Tier", "tier", when=bool),
        Column("Radius", "radius"),
        Column(
            "Icon",
            "icon",
            lambda v: (
                "File:%s tower icon.png"
                % v.replace("Art/2DArt/UIImages/InGame/Blight/Tower Icons/Icon", "")
            ),
            when=lambda v: v.startswith("Art/2DArt/UIImages/InGame/Blight/Tower Icons"),
        ),
    )

    def blight(self, parsed_args):
        data = {
            "blight_crafting_recipes": [],
            "blight_crafting_recipes_items": [],
            "blight_towers": [],
        }
        for row in self.rr["BlightCraftingRecipes.dat64"]:
            recipe = project(row, self._BLIGHT_CRAFTING_RECIPES)
            data["blight_crafting_recipes"].append(recipe)
            for i, oil in enumerate(row["BlightCraftingItemsKeys"], 1):
                data["blight_crafting_recipes_items"].append(
                    {
                        "ordinal": i,
                        "recipe_id": recipe["id"],
                        "item_id": game_id(oil["BaseItemTypesKey"]),
                    }
                )

        for row in self.rr["BlightTowers.dat64"]:
            tower = project(row, self._BLIGHT_TOWERS)
            costs = self._index_for("BlightTowersPerLevel.dat64", "BlightTowersKey")
            tower["cost"] = costs[row][0]["Cost"]
            data["blight_towers"].append(tower)
        return LuaFormatter.modules(data, "Blight")

    _DELVE_LEVEL_SCALING = (
        *copied("Depth", "MonsterLevel", "SulphiteCost", "DarknessResistance", "LightRadius"),
        Column("MoreMonsterLife", "monster_life"),
        Column("MoreMonsterDamage", "monster_damage"),
    )

    _DELVE_RESOURCE_PER_LEVEL = copied("AreaLevel", "Sulphite")

    _DELVE_UPGRADES = (
        Column("DelveUpgradeTypeKey", "type", lambda v: v.name.lower()),
        Column("UpgradeLevel", "level"),
    )

    _DELVE_CRAFTING_MODIFIERS = (
        Column("BaseItemTypesKey", "base_item_id", game_id),
        Column("AddedModsKeys", "added_modifier_ids", _ids),
        Column("ForcedAddModsKeys", "forced_modifier_ids", _ids),
        Column("SellPrice_ModsKeys", "sell_price_modifier_ids", _ids),
        Column("ForbiddenDelveCraftingTagsKeys", "forbidden_tags", _tags),
        Column("AllowedDelveCraftingTagsKeys", "allowed_tags", _tags),
        Column("CorruptedEssenceChance", "corrupted_essence_chance"),
        Column("CanMirrorItem", "can_mirror"),
        Column("CanImproveQuality", "can_quality"),
        Column("CanRollWhiteSockets", "can_roll_white_sockets"),
        Column("HasLuckyRolls", "is_lucky"),
    )

    def delve(self, parsed_args):
        data = {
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
            data["delve_upgrades"].append(upgrade | {"cost": row["Cost"]})
            stats = _ids(row["StatsKeys"])
            values = row["StatValues"]
            # Dynamite radius has a second amount with no corresponding stat.
            if stats == ["delve_dynamite_radius_+%"] and len(values) == 2:
                values = values[:1]
            for stat, value in zip(stats, values, strict=True):
                data["delve_upgrade_stats"].append(upgrade | {"id": stat, "value": value})

        for row in self.rr["DelveCraftingModifiers.dat64"]:
            item_id = game_id(row["BaseItemTypesKey"])
            if "RandomFossilOutcome" in item_id:
                continue
            data["fossils"].append(project(row, self._DELVE_CRAFTING_MODIFIERS))
            for prefix, kind in (("NegativeWeight", "override"), ("Weight", "added")):
                weights = zip(row[f"{prefix}_TagsKeys"], row[f"{prefix}_Values"], strict=True)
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

    _HARVEST_CRAFT_OPTIONS = (
        Column("Id", "id"),
        Column("Text", "effect_html"),
        Column("Tier", "tier", lambda v: v.rowid),
        Column("Description", "effect"),
        *copied("IsEnchant", "IsProportionalToStackSize"),
        # 0 for all modes, 1 for normal, 2 for Ruthless.
        Column("GameMode", "game_mode"),
    )

    def harvest(self, parsed_args):
        tags = HarvestTagHandler(self.rr)
        options = []
        for row in self.rr["HarvestCraftOptions.dat64"]:
            option = project(row, self._HARVEST_CRAFT_OPTIONS)
            option["ordinal"] = row.rowid
            option["effect_html"] = self._format_description_tags(row["Text"], tags)
            for kind, cost in row["Lifeforce"]:
                option[f"cost_{kind.name_lower}"] = cost
            options.append(option)

        return LuaFormatter.modules(
            {"harvest_crafting_options": options},
            "Harvest",
            extra_pages=("Template:Harvest/cargo/%s/store_data_1",),
        )

    _HEIST_AREAS = (
        Column("Id", "id"),
        Column("WorldAreasKeys", "area_ids", _ids, when=bool),
        Column("HeistJobsKeys", "job_ids", _ids, when=bool),
        Column("Contract_BaseItemTypesKey", "contract_id", game_id),
        Column("Blueprint_BaseItemTypesKey", "blueprint_id", game_id),
        Column("ClientStringsKey", "reward_text", text_of),
    )

    _HEIST_JOBS = copied("Id", "Name")

    _HEIST_NPCS = (
        Column("MonsterVarietiesKey", "id", game_id),
        Column("Name", "name"),
        Column("HeistJobsKey", "job_id", game_id, when=bool),
        Column("Inventory", "can_equip", bool, when=bool),
    )

    def heist(self, parsed_args):
        data = {
            "heist_areas": project_table(self.rr, "HeistAreas.dat64", self._HEIST_AREAS),
            "heist_jobs": project_table(self.rr, "HeistJobs.dat64", self._HEIST_JOBS),
            "heist_npcs": [],
            "heist_npc_skills": [],
            "heist_npc_stats": [],
        }

        for row in self.rr["HeistNPCs.dat64"]:
            npc = project(row, self._HEIST_NPCS)
            data["heist_npcs"].append(npc)
            npc_id = npc["id"]
            data["heist_npc_skills"].extend(
                {"npc_id": npc_id, "job_id": game_id(job), "level": row["SkillLevel_Values"][i]}
                for i, job in enumerate(row["SkillLevel_HeistJobsKeys"])
            )
            stats = [game_id(r["StatsKey"]) for r in row["HeistNPCStatsKeys"]]
            if stats:
                data["heist_npc_stats"].extend(_stat_rows(row, stats, npc_id=npc_id))
                npc["stat_text"] = self._stat_text(stats, row["StatValues"])

        return LuaFormatter.modules(data, "Heist")

    _PANTHEON = copied("Id", "IsMajorGod")

    _PANTHEON_SOULS = (
        Column("WorldArea", "target_area_id", game_id),
        Column("CapturedMonster", "target_monster_id", lambda v: game_id(v[0])),
        Column("CapturedVessel", "item_id", game_id),
    )

    def pantheon(self, parsed_args):
        data = {"pantheon": [], "pantheon_souls": [], "pantheon_stats": []}
        for row in self.rr["PantheonPanelLayout.dat64"]:
            if row["IsDisabled"]:
                continue
            god = game_id(row)
            data["pantheon"].append(project(row, self._PANTHEON))
            for i in range(1, 5):
                stats = _ids(row[f"Effect{i}_StatsKeys"])
                if not stats:
                    continue
                values = row[f"Effect{i}_Values"]
                # Slot one is the god. Later slots index the associated souls.
                soul = {}
                if i > 1:
                    souls = self._index_for("PantheonSouls.dat64", "PanelLayout")[row]
                    soul = project(souls[i - 2], self._PANTHEON_SOULS)
                soul.update(
                    id=god,
                    ordinal=i,
                    name=row[f"GodName{i}"],
                    stat_text=self._stat_text(stats, values),
                )
                data["pantheon_souls"].append(soul)
                owner = {"pantheon_id": god, "pantheon_ordinal": i}
                data["pantheon_stats"].extend(
                    owner | {"ordinal": j, "stat": stat, "value": value}
                    for j, (stat, value) in enumerate(zip(stats, values, strict=True), 1)
                )

        return LuaFormatter.modules(data, "Pantheon")

    _SYNTHESIS_AREAS = (
        *copied("Id", "MinLevel", "MaxLevel", "Weight", "Name"),
        Column("SynthesisAreaSizeKey", "size", lambda v: v.rowid),
    )

    _SYNTHESIS_GLOBAL_MODS = (
        Column("ModsKey", "mod_id", game_id),
        *copied("MinLevel", "MaxLevel", "Weight"),
    )

    def synthesis(self, parsed_args):
        data = {
            "synthesis_areas": project_table(
                self.rr, "SynthesisAreas.dat64", self._SYNTHESIS_AREAS
            ),
            "synthesis_global_mods": project_table(
                self.rr, "SynthesisGlobalMods.dat64", self._SYNTHESIS_GLOBAL_MODS
            ),
        }

        return LuaFormatter.modules(data, "Synthesis")

    _TYPES = (
        Column("Id", "id"),
        Column("MonsterResistancesKey", "monster_resistance_id", game_id, when=bool),
        Column("Armour", "armour_multiplier", lambda v: v / 100),
        Column("Evasion", "evasion_multiplier", lambda v: v / 100),
        Column("DamageSpread", "damage_spread", lambda v: v / 100),
    )

    _RESISTANCES = (
        Column("Id", "id"),
        *(
            Column(f"{element}{tier}", f"{part}_{element.lower()}")
            for tier, part in (("Normal", "part1"), ("Cruel", "part2"), ("Merciless", "maps"))
            for element in ("Fire", "Cold", "Lightning", "Chaos")
        ),
    )

    _LIFE_SCALING = {
        "MagicMonsterLifeScalingPerLevel.dat64": (lua_column("Life", "magic"),),
        "RareMonsterLifeScalingPerLevel.dat64": (lua_column("Life", "rare"),),
    }

    _CRAFTING_BENCH_OPTIONS = (
        Column(
            "HideoutNPCsKey",
            "npc",
            lambda v: (
                game_id(v["Hideout_NPCsKey"]["NPCMasterKey"])
                if v["Hideout_NPCsKey"]["NPCMasterKey"]
                else None
            ),
        ),
        Column("Order", "ordinal"),
        # The virtual field always has two slots, even when both are empty.
        Column(
            "AddModOrEnchantment",
            "mod_id",
            lambda v: next(game_id(r) for r in v if r is not None),
            when=any,
        ),
        Column("RequiredLevel", "required_level", when=positive),
        Column("Name", "name", when=bool),
        Column("ItemClasses", "item_classes", lambda v: [r["Name"] for r in v], when=bool),
        Column("ItemClasses", "item_classes_ids", _ids, when=bool),
        Column("Links", "links", when=positive),
        Column("SocketColours", "socket_colours", when=bool),
        Column("Sockets", "sockets", when=positive),
        Column("Description", "description", when=bool),
        # Fall back to the area name for recipes without an unlock description.
        Column(
            "RecipeIds",
            "recipe_unlock_location",
            lambda v: ", ".join(r["UnlockDescription"] or r["UnlockArea"]["Name"] for r in v),
            when=bool,
        ),
        Column("Tier", "rank"),
        Column(
            "CraftingItemClassCategories",
            "item_class_categories",
            lambda v: [r["Text"] for r in v],
            when=bool,
        ),
        Column("SortCategory", "affix_type", game_id),
    )

    def crafting_bench(self, parsed_args):
        data = {"crafting_bench_options": [], "crafting_bench_options_costs": []}
        for row in self.rr["CraftingBenchOptions.dat64"]:
            fields = project(row, self._CRAFTING_BENCH_OPTIONS)
            fields["id"] = row.rowid
            data["crafting_bench_options"].append(fields)
            data["crafting_bench_options_costs"].extend(
                {"option_id": row.rowid, "name": item["Name"], "amount": amount}
                for item, amount in zip(row["Cost_BaseItemTypes"], row["Cost_Values"], strict=True)
            )

        return LuaFormatter.modules(data, "Crafting bench")

    _DATA = (
        lua_column("Id", "id"),
        lua_column("Unknown1", "min_count"),
        lua_column("Unknown2", "max_count"),
        lua_column("Unknown0", "additional_count"),
        lua_column("BossMonsterCount", "boss_count"),
        lua_column("BossMonsterSpawnChance", "boss_chance"),
    )

    def _members(self, pack, entries, data, result):
        data["areas"] = [
            {"area_id": game_id(area), "name": area["Name"], "weight": weight}
            for area, weight in zip(pack["WorldAreasKeys"], pack["Data0"], strict=True)
        ]
        data["monsters"] = [
            monster(entry["MonsterVarietiesKey"])
            for entry in entries
            if entry["MonsterVarietiesKey"]
        ]
        data["boss_monsters"] = [monster(boss) for boss in pack["BossMonster_MonsterVarietiesKeys"]]

    def _extra_packs(self, result):
        necro_data = {}
        for pack in self.rr["NecropolisPacks.dat64"]:
            data = {"id": game_id(pack), "name": pack["Name"]}

            description = markup_to_wiki(pack["Description"]).splitlines()
            for type_tag in self.rr["CorpseTypeTags.dat64"]:
                if type_tag["Name"] in description[0]:
                    description[0] = "{{moncat|%s}}%s" % (
                        game_id(type_tag["Tag"]),
                        description[0],
                    )
            data["description"] = "\n* ".join(description)

            if pack["PackLeader2"]:
                leader: list[str] = markup_to_wiki(pack["PackLeader2"]).splitlines()

                for i in range(1, len(leader)):
                    line = leader[i]
                    if line and "Pack Leader" not in line:
                        bullet = "*" if line.startswith("{{c|white|") else "**"
                        leader[i] = f"{bullet} {line}"
                if leader:
                    data["leader"] = "\n".join(leader)

            if pack["Mod"]:
                data["mod_id"] = game_id(pack["Mod"])

            monster_packs = self._index_for("MonsterPacks.dat64", "NecropolisPack")[pack]
            if monster_packs:
                data["monster_pack_ids"] = _ids(monster_packs)

            necro_data[game_id(pack)] = data

        ember_data = {
            row["Item"]["Name"]: {"item_id": game_id(row["Item"]), "pack_id": game_id(row["Pack"])}
            for row in self.rr["ItemisedNecropolisPacks.dat64"]
        }

        for key, data in [
            ("Necropolis_packs", necro_data),
            ("Necropolis_pack_lookup", ember_data),
        ]:
            result.append(LuaFormatter.module(key.lower(), f"{key}/data", data, br=False))

    _MERCENARY_CLASSES = (
        Column("Id", "id"),
        Column("HouseName", "house"),
        Column("Attribute", "attribute", game_id),
    )

    _MERCENARY_BUILDS = (
        Column("Id", "id"),
        Column("Class", "class_id", game_id),
        Column("Skills1", "primary_skill_ids", lambda v: [r.rowid for r in v], when=bool),
        Column("Skills2Count", "secondary_skill_count", when=positive),
        Column("Skills2", "secondary_skill_ids", lambda v: [r.rowid for r in v], when=bool),
        Column("Skills3Count", "tertiary_skill_count", when=positive),
        Column("Skills3", "tertiary_skill_ids", lambda v: [r.rowid for r in v], when=bool),
        Column("Tags", "tags", _ids, when=bool),
        Column("Name", "name"),
        Column("IsInfamous", "is_infamous", when=bool),
        Column(
            "WieldableTypes",
            "weapon_class_ids",
            lambda v: [game_id(r["ItemClass"]) for r in v],
            when=bool,
        ),
        Column("ExtraStats", "build_stat_ids", _ids, when=bool),
    )

    _MERCENARY_BUILD_EXTRA_STATS = (
        Column("Id", "id"),
        Column("Stat", "stat_id", game_id),
        *copied("Value1", "Value2", "Value3"),
        Column("Category", "category", game_id),
    )

    _MERCENARY_SKILLS = (
        Column("GrantedEffect", "skill_id", game_id),
        Column("SupportCount", "support_count", game_id),
        Column("PossibleSupports", "support_ids", _ids, when=bool),
        *copied("Name", "Description"),
        Column("SkillFamily", "family", game_id, when=bool),
        Column("HouseIcon", "icon", _icon, when=bool),
    )

    _MERCENARY_SUPPORTS = (
        *copied("Id", "Name"),
        Column("SupportFamily", "family", game_id, when=bool),
        Column("GemIcon", "icon", _icon, when=bool),
        Column("Tier", "tier"),
    )

    def mercenaries(self, parsed_args):
        self._image_init(parsed_args)
        files = defaultdict(list)

        def icon(role, row, fields, column):
            if not row[column]:
                return
            path = row[column]
            data = self.file_system.get_file(path) if parsed_args.store_images else None
            name = str(fields["icon"]) + f" mercenary {role} icon"
            files[role + "s"].append((name + ".png", path))
            if data is not None:
                self._write_dds(
                    data=data,
                    out_path=os.path.join(self._img_path, name + ".dds"),
                    parsed_args=parsed_args,
                )

        data = {
            "classes": project_table(self.rr, "MercenaryClasses.dat64", self._MERCENARY_CLASSES),
            "builds": project_table(self.rr, "MercenaryBuilds.dat64", self._MERCENARY_BUILDS),
            "build_stats": project_table(
                self.rr,
                "MercenaryBuildExtraStats.dat64",
                self._MERCENARY_BUILD_EXTRA_STATS,
            ),
            "skills": [],
            "supports": [],
            "support_stats": [],
        }

        for row in self.rr["MercenarySkills.dat64"]:
            skill = project(row, self._MERCENARY_SKILLS)
            skill["id"] = row.rowid
            data["skills"].append(skill)
            icon("skill", row, skill, "HouseIcon")

        for row in self.rr["MercenarySupports.dat64"]:
            support = project(row, self._MERCENARY_SUPPORTS)
            data["supports"].append(support)
            if stats := _ids(row["Stats"]):
                data["support_stats"].extend(_stat_rows(row, stats, support_id=game_id(row)))
                support["stat_text"] = self._stat_text(
                    stats, row["StatValues"], "mercenary_support_stat_descriptions.csd"
                )
            icon("support", row, support, "GemIcon")

        return LuaFormatter.modules(
            data,
            "Mercenaries",
            file_prefix="mercenaries_",
            files=files,
            extra_pages=("Template:Mercenaries/cargo/%s/store_data_1",),
        )
