"""Wiki item exporter

https://poe2wiki.net
"""

import math
import os
import re
import warnings
from collections import OrderedDict
from collections.abc import Mapping

from PIL import Image

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.it import ITFile
from PyPoE.wiki.arguments import add_item_filter_arguments
from PyPoE.wiki.columns import Column, positive, present
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import SHADE_LUT, _shade_gem, flask_icon
from PyPoE.wiki.images import _colorize_rgba as _colorize_rgba
from PyPoE.wiki.images import _resize_icon as _resize_item_icon
from PyPoE.wiki.images import _shade_sigil as _shade_map_sigil
from PyPoE.wiki.items import ItemBuilder, poe2_component
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.gem_infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    compact_gem,
)
from PyPoE.wiki.poe2.item_constants import EXCLUSIONS, TITLES
from PyPoE.wiki.poe2.item_infobox import format_item_infobox
from PyPoE.wiki.poe2.page import WikiPageEntry
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.poe2.skills import SkillParserShared
from PyPoE.wiki.wikitext import TemplateMatch


def _skip(*_):
    return False


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        # for skills
        "radius",
        "radius_description",
        "radius_secondary",
        "radius_secondary_description",
        "radius_tertiary",
        "radius_tertiary_description",
        # all items
        "name_list",
        "quality",
        # Icons & Visuals
        "inventory_icon",
        "alternate_art_inventory_icons",
        "frame_type",
        "influences",
        "card_background",
        "skill_icon",
        # Drop restrictions
        "drop_enabled",
        "acquisition_tags",
        "drop_areas",
        "drop_text",
        "drop_monsters",
        "is_drop_restricted",
        "drop_level_maximum",
        "drop_rarities_ids",
        # Item flags
        "is_corrupted",
        "is_mirrored",
        "is_fractured",
        "is_synthesised",
        "is_searing_exarch_item",
        "is_eater_of_worlds_item",
        "is_veiled",
        "is_replica",
        "can_not_be_traded_or_modified",
        "is_sellable",
        "is_in_game",
        "is_unmodifiable",
        "is_account_bound",
        "suppress_improper_modifiers_category",
        "disable_automatic_recipes",
        # Version information
        "release_version",
        "removal_version",
    )
    COPY_MATCH = re.compile(
        r"^(recipe|sell_price|inherent_skill[0-9]+_(?:min|max)_level|implicit[0-9]+_(?:text|random_list)).*",
        re.UNICODE,
    )

    NAME = "Item"
    INDENT = 0
    ADD_INCLUDE = False


class ItemWikiCondition(WikiCondition):
    NAME = "Item"

    def match(self, existing_text: str) -> TemplateMatch | None:
        match = super().match(existing_text)
        # The legacy bulk writer would erase the compact blocks and art fields.
        return match if match is not None and "gem_format" not in match["kwargs"] else None

    def _get_text(self, data: Mapping[str, object]) -> str:
        if self.cmdargs.format == "template":
            return format_item_infobox(data)
        if "gem_format" in data:
            raise ValueError("PoE 2 gems export only as compact Item wikitext; omit --format lua")
        return super()._get_text(data)


class ItemsHandler(ExporterHandler):
    def __init__(self, sub_parser, *args, **kwargs):
        super().__init__(self, sub_parser, *args, **kwargs)
        self.parser = sub_parser.add_parser("items", help="Export items data")
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        core_sub = self.parser.add_subparsers()

        #
        # Generic base item export
        #
        item_parser = core_sub.add_parser("item", help="Regular item export")
        item_parser.set_defaults(func=lambda args: item_parser.print_help())
        sub = item_parser.add_subparsers()

        self.add_default_subparser_filters(sub, cls=ItemsParser, type="item")

        item_filter_parser = sub.add_parser(
            "filter",
            help="Extracts all items matching various filters",
        )
        self.add_default_parsers(
            parser=item_filter_parser,
            cls=ItemsParser,
            func=ItemsParser.by_filter,
            type="item",
        )
        add_item_filter_arguments(item_filter_parser)

    def add_default_parsers(self, *args, type=None, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        parser = kwargs["parser"]
        self.add_format_argument(parser)
        parser.add_argument(
            "--disable-english-file-links",
            help="Disables putting english file links in inventory icon for non English languages",
            action="store_false",
            dest="english_file_link",
            default=True,
        )

        if type == "item":
            self.add_image_arguments(parser)


class ItemsParser(ItemBuilder[ExporterResult], SkillParserShared):
    _regex_format = re.compile(r"(?P<index>x|y|z)" r"(?:[\W]*)" r"(?P<tag>%|second)", re.IGNORECASE)

    # Select the item first, then read the translations needed by its renderer.
    _files = []
    _LOCALIZED_TRANSLATIONS = True

    _CLASS_KEY = "ItemClass"

    # Item inventory icons are scaled down so that this is the largest dimension
    _ICON_MAX_DIMENSION = 420

    _IGNORE_DROP_LEVEL_CLASSES = (
        "Active Skill Gem",
        "Meta Skill Gem",
        "InstanceLocalItem",
    )

    # For some reason these items have different drop level in game and in BaseItemTypes.dat
    _DROP_LEVEL_BY_ID = {
        # Amulets
        "Metadata/Items/Amulets/FourAmulet8": 22,
        # Sceptres
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6a": 24,
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6b": 24,
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre6c": 24,
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptreUnique1": 24,
    }

    _REQUIRED_LEVEL_BY_ID = {
        # Amulets
        "Metadata/Items/Amulets/FourAmulet8": 24,
        # Staves
        "Metadata/Items/Weapons/TwoHandWeapons/Staves/FourStaff3": 1,
    }

    # Inherent skills on these item classes can roll levels 1-20.
    _INHERENT_SKILL_LEVEL_CLASSES = {
        "Claw",
        "Dagger",
        "One Hand Sword",
        "One Hand Axe",
        "One Hand Mace",
        "Bow",
        "Two Hand Sword",
        "Two Hand Axe",
        "Two Hand Mace",
        "Talisman",
        "FishingRod",
        "Warstaff",
        "Crossbow",
        "Flail",
        "Sceptre",
        "Wand",
        "Staff",
    }
    # The effect table has rows above 20, but 0.3.0 caps inherent skill rolls at 20.
    _INHERENT_SKILL_MAX_LEVEL = 20
    _INHERENT_SKILL_FIXED_LEVELS = {"ShieldBlockPlayer", "ParryPlayer", "SpearThrowPlayer"}

    _titles = TITLES
    _exclusions = EXCLUSIONS

    _LANG = {
        "English": {
            "Low": "Low Tier",
            "Mid": "Mid Tier",
            "High": "High Tier",
            "Uber": "Max Tier",
            "decoration": "%s (%s %s decoration)",
            "decoration_wounded": "%s (%s %s decoration, Wounded)",
            "of": "%s of %s",
            "descent": "Descent",
        },
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._parsed_args = None
        self._language = self.lang
        if self._language != "English":
            self.rr2 = RelationalReader(
                path_or_file_system=self.file_system,
                defer_relations=True,
                read_options={
                    "use_dat_value": False,
                    "auto_build_index": True,
                },
                specification=self.specification,
                raise_error_on_missing_relation=False,
                language=Language("English"),
            )
        else:
            self.rr2 = None
        # Keep gems out of bulk runs, but allow an explicitly requested gem's Item template.
        if getattr(kwargs.get("parsed_args"), "include_gems", False):
            self._exclusions = self._exclusions.allowing(GEM_CLASSES)

    def _skill_gem(self, infobox: OrderedDict, base_item_type):
        gems = self.rr["SkillGems.dat64"].index["BaseItemType"].get(base_item_type.rowid)
        if not gems:
            return False

        result = []
        for skill_gem in gems:
            for gem_type in skill_gem["GemEffects"]:
                if gem_type is None or gem_type["GrantedEffect"] is None:
                    continue
                copy = infobox.copy()
                if self._skill_gem_type(copy, base_item_type, skill_gem, gem_type):
                    result.append(copy)

        return result

    def _skill_gem_type(self, infobox: OrderedDict, base_item_type, skill_gem, gem_type):
        name = gem_type["Name"]
        if "[DNT" in name:
            return False
        if skill_gem["IsVaalVariant"]:
            infobox["is_vaal_skill_gem"] = True
            if gem_type["ItemColor"] != constants.GEM_STYLES.DEFAULT:
                return False
        if skill_gem["VaalVariant_BaseItemType"]:
            infobox["vaal_variant_id"] = game_id(skill_gem["VaalVariant_BaseItemType"])
        if name:
            infobox["name"] = name
            infobox["base_item_id"] = infobox.pop("metadata_id")

        # SkillGems.dat
        attr_map = {
            "strength": skill_gem["StrengthRequirementPercent"],
            "dexterity": skill_gem["DexterityRequirementPercent"],
            "intelligence": skill_gem["IntelligenceRequirementPercent"],
        }
        try:
            attr_weight = 100 / (
                attr_map["strength"] + attr_map["dexterity"] + attr_map["intelligence"]
            )
        except ZeroDivisionError:
            attr_weight = 1
        for k, v in attr_map.items():
            percent = math.floor(v * attr_weight)
            if percent > 0:
                infobox[k + "_percent"] = percent

        infobox["gem_tags"] = parser.strip_keywords(
            ", ".join([gt["Name"] for gt in gem_type["GemTags"] if gt["Name"]])
        )

        infobox["gem_tier"] = skill_gem["CraftingLevel"]
        infobox["gem_effect_id"] = game_id(gem_type)

        ge = gem_type["GrantedEffect"]

        infobox["skill_id"] = game_id(ge)
        additional = gem_type["AdditionalGrantedEffects"]
        if additional:
            infobox["additional_skill_ids"] = ", ".join(game_id(a) for a in additional)

        max_level = 20

        # Active skills descriptions come from ActiveSkill.dat
        if ge["IsSupport"]:
            max_level = 1

            self.rr["SupportGems.dat64"].ensure_index("SkillGem")

            support = self.rr["SupportGems.dat64"].index["SkillGem"].get(skill_gem.rowid, ())
            if support:
                support_gem = support.only()
                infobox["support_gem_category"] = ", ".join(
                    f["Text"] for f in support_gem["Family"]
                )
                if support_gem["FlavourText"]:
                    infobox["flavour_text"] = parser.parse_and_handle_description_tags(
                        rr=self.rr,
                        text=support_gem["FlavourText"]["Text"],
                    )

                # Only lineage supports have required level.
                if support_gem["IsLineage"]:
                    infobox["required_level"] = skill_gem["MinLevelReq"]
                else:
                    infobox.pop("required_level", None)
                    infobox.pop("drop_level", None)

            if gem_type["SupportText"]:
                infobox["gem_description"] = parser.process_keywords(gem_type["SupportText"])

        primary = OrderedDict()
        self._skill(
            gra_eff=ge,
            infobox=primary,
            parsed_args=self._parsed_args,
            msg_name=base_item_type["Name"],
            max_level=max_level,
            skill_gem=skill_gem,
            gem_effect=gem_type,
        )

        for k, v in primary.items():
            infobox[k] = v

        return True

    def _inherent_skill_max_level(self, effect_id):
        max_level = 0
        for row in self.rr["GrantedEffectsPerLevel.dat64"]:
            if row["GrantedEffect"] and game_id(row["GrantedEffect"]) == effect_id:
                max_level = max(max_level, row["Level"])
        return min(max_level, self._INHERENT_SKILL_MAX_LEVEL)

    def _type_inherent_skill(self, infobox, base_item_type):
        self.rr["ItemInherentSkills.dat64"].ensure_index("BaseItemType")

        items = (
            self.rr["ItemInherentSkills.dat64"].index["BaseItemType"].get(base_item_type.rowid, [])
        )

        skills = []

        for item in items:
            for skill in item["SkillsGranted"]:
                skills.append(game_id(skill["GemEffects"][0]["GrantedEffect"]))

        # Spear throw
        if game_id(base_item_type["ItemClass"]) == "Spear":
            skills.append("SpearThrowPlayer")

        can_roll_levels = game_id(base_item_type["ItemClass"]) in self._INHERENT_SKILL_LEVEL_CLASSES
        i = 0
        while i < len(skills):
            prefix = f"inherent_skill{i + 1}_"
            infobox[prefix + "id"] = skills[i]
            if skills[i] in self._INHERENT_SKILL_FIXED_LEVELS:
                infobox[prefix + "min_level"] = 0
                infobox[prefix + "max_level"] = 0
            elif can_roll_levels:
                max_level = self._inherent_skill_max_level(skills[i])
                if max_level > 1:
                    # The wiki derives the minimum from the item's required level.
                    infobox[prefix + "max_level"] = max_level
            i = i + 1

        return True

    def _type_level(self, infobox, base_item_type):
        infobox["required_level"] = self._REQUIRED_LEVEL_BY_ID.get(
            game_id(base_item_type), base_item_type["DropLevel"]
        )
        return True

    _type_attribute = poe2_component(
        "AttributeRequirements.dat64",
        columns=(
            Column("ReqStr", "required_strength", when=positive),
            Column("ReqDex", "required_dexterity", when=positive),
            Column("ReqInt", "required_intelligence", when=positive),
        ),
        missing="warn",
    )

    _type_armour = poe2_component(
        "ArmourTypes.dat64",
        columns=(
            Column("Armour", "armour_min", when=positive),
            Column("Armour", "armour_max", when=positive),
            Column("Evasion", "evasion_min", when=positive),
            Column("Evasion", "evasion_max", when=positive),
            Column("EnergyShield", "energy_shield_min", when=positive),
            Column("EnergyShield", "energy_shield_max", when=positive),
            Column(
                "IncreasedMovementSpeed",
                "movement_speed",
                lambda v: f"{v / 100:n}",
                when=lambda v: v != 0,
            ),
        ),
    )

    _type_shield = poe2_component(
        "ShieldTypes.dat64",
        columns=(Column("Block", "block"),),
    )

    def _apply_flask_buffs(self, infobox, base_item_type, flasks):
        for buff in flasks["UtilityBuff"]:
            stats = [game_id(s) for s in buff["BuffDefinition"]["StatsKeys"]] + [
                game_id(s) for s in buff["BuffDefinition"]["GrantedFlags"]
            ]
            values = buff["StatValues"] + [1 for _ in buff["BuffDefinition"]["GrantedFlags"]]
            tr = self.tc["stat_descriptions.csd"].get_translation(
                stats,
                values,
                full_result=True,
                lang=self._language,
            )
            infobox["buff_stat_text"] = parser.process_keywords(
                self._format_lines([parser.make_inter_wiki_links(line) for line in tr.lines])
            )

    _type_flask = poe2_component(
        "Flasks.dat64",
        columns=(
            Column("LifePerUse", "flask_life", when=positive),
            Column("ManaPerUse", "flask_mana", when=positive),
            Column("RecoveryTime", "flask_duration", lambda v: f"{v / 10:n}", when=positive),
            Column("BuffDefinition", "buff_id", game_id, when=bool),
        ),
        extra=_apply_flask_buffs,
    )

    _type_flask_charges = poe2_component(
        "ComponentCharges.dat64",
        key="BaseItemTypesKey",
        source="Id",
        columns=(
            Column("MaxCharges", "charges_max"),
            Column("PerCharge", "charges_per_use"),
        ),
    )

    _type_weapon = poe2_component(
        "WeaponTypes.dat64",
        columns=(
            Column("Critical", "critical_strike_chance", lambda v: f"{v / 100:n}"),
            Column("Speed", "attack_speed", lambda v: f"{round(1000 / v, 2):n}"),
            Column("DamageMin", "physical_damage_min"),
            Column("DamageMax", "physical_damage_max"),
            Column("RangeMax", "weapon_range", lambda v: f"{v / 10:n}"),
            Column("ReloadTime", "reload_time", lambda v: f"{v / 1000:n}", when=positive),
        ),
    )

    _type_spirit = poe2_component(
        "ItemSpirit.dat64",
        columns=(Column("SpiritGranted", "spirit", when=present),),
        missing="warn",
    )

    _type_quest_item = poe2_component(
        "QuestItems.dat64",
        columns=(
            Column(
                "HelpText", "help_text", lambda v: parser.process_keywords(v["Text"]), when=bool
            ),
            Column(
                "Description",
                "description",
                lambda v: parser.process_keywords(v["Text"]),
                when=bool,
            ),
        ),
    )

    def _currency_extra(self, infobox, base_item_type, currency):
        if infobox.get("description"):
            infobox["description"] = parser.process_keywords(
                parser.parse_and_handle_description_tags(
                    rr=self.rr,
                    text=infobox["description"],
                )
            )
        if infobox.get("help_text"):
            infobox["help_text"] = parser.process_keywords(
                parser.parse_and_handle_description_tags(
                    rr=self.rr,
                    text=infobox["help_text"],
                )
            )

        return True

    _type_currency = poe2_component(
        "CurrencyItems.dat64",
        columns=(
            Column("StackSize", "stack_size"),
            Column("Description", "description", when=bool),
            Column("Directions", "help_text", when=bool),
            Column("CurrencyTab_StackSize", "stack_size_currency_tab", when=positive),
        ),
        extra=_currency_extra,
        missing="warn",
    )

    _type_tiered_currency = poe2_component(
        "TieredCurrency.dat64",
        columns=(Column("MinimumModLevel", "crafting_mod_level_min", when=bool),),
        missing="ignore",
    )

    def _type_map_extra(self, infobox, base_item_type, waystone):
        self.rr["MapTiers.dat64"].ensure_index("Tier")

        for map_tier in self.rr["MapTiers.dat64"]:
            if map_tier["Tier"] == waystone["Tier"]:
                infobox["map_area_level"] = map_tier["Level"]
                break

        return True

    _type_map = poe2_component(
        "Maps.dat64",
        columns=(Column("Tier", "map_tier"),),
        extra=_type_map_extra,
    )

    def _type_essence_extra(self, infobox, base_item_type, essence):
        self.rr["EssenceMods.dat64"].ensure_index("Essence")

        essence_mods = self.rr["EssenceMods.dat64"].index["Essence"][essence]
        if len(essence_mods) == 0:
            return True

        results = []
        for mod in essence_mods:
            target_row = mod["TargetItemCategory"]
            if isinstance(target_row, int):
                try:
                    target_row = self.rr["EssenceTargetItemCategories.dat64"][target_row]
                except (KeyError, FileNotFoundError):
                    target_row = None
            target = parser.process_keywords(target_row["Text"]) if target_row else ""
            desc = mod["Text"]

            # Extract from Mod or DisplayMod if no explicit text
            if not desc:
                for mod_key in ("Mod", "DisplayMod"):
                    if mod[mod_key]:
                        stats = self._get_stats(mod=mod[mod_key])
                        desc = "<br>".join(stats)
                        break

            results.append((target, parser.process_keywords(desc)))

        # Append results to infobox
        for target, desc in results:
            infobox["description"] += f"<br>{target}: {desc}"

        return True

    _type_essence = poe2_component(
        "Essences.dat64",
        columns=(Column("MonsterMod", "essence_monster_modifier_ids", game_id, when=bool),),
        extra=_type_essence_extra,
        missing="ignore",
    )

    _type_liquid_emotion = poe2_component(
        "BlightCraftingItems.dat64",
        columns=(
            Column("Tier", "liquid_emotion_tier"),
            Column("EnchantedMod", "liquid_emotion_mod", game_id, when=bool),
        ),
        missing="ignore",
    )

    _type_abyss_bones = poe2_component(
        "AbyssBenchTicketTypes.dat64",
        columns=(
            Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
            Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        ),
        missing="ignore",
    )

    def _type_soulcore_extra(self, infobox, base_item_type, soulcore):
        # The 1.0 SoulCores Type field is a record, not a plain id. The shared
        # 0.5 output keeps the old value, so clean it only for 1.0.
        if getattr(self.specification, "poe2_patch", None):
            soulcore_type = soulcore["Type"]
            infobox["augment_type_id"] = game_id(soulcore_type)
            infobox["augment_type"] = parser.strip_keywords(soulcore_type["Name"])

        # Some have extra desc that is not in game
        if infobox.get("description"):
            infobox.pop("description")

        results = OrderedDict(
            (
                ("generic", []),
                ("bonded", []),
            )
        )

        # Stats
        self.rr["SoulCoreStats.dat64"].ensure_index("SoulCore")

        for sc in self.rr["SoulCoreStats.dat64"].index["SoulCore"][soulcore]:
            if sc["StatCategory"]["Display"]:
                target = sc["StatCategory"]["Display"]
            else:  # Unsure if this is that or something else
                target = sc["StatCategory"]["TargetItemClasses"][0]["Name"]

            def get_stats(stats, values):
                stats = [game_id(s) for s in stats]
                values = values
                return "<br>".join(
                    self._get_stats(
                        stats=stats, values=values, translation_file="stat_descriptions.csd"
                    )
                )

            # Get stats
            if sc["Stats"]:
                results["generic"].append([target, get_stats(sc["Stats"], sc["StatsValues"])])
            if sc["BondedStats"]:
                results["bonded"].append(
                    [target, get_stats(sc["BondedStats"], sc["BondedStatsValues"])]
                )

        # Join stats into one string
        for key, value in results.items():
            if value:
                results[key] = parser.process_keywords(
                    "<br>".join(f"{target}: {desc}" for target, desc in value)
                )

        # Finish
        parts = []
        if results["generic"]:
            parts.append(results["generic"])
        if results["bonded"]:
            parts.append("Bonded:<br>" + results["bonded"])

        if results["generic"]:
            infobox["augment_stat_text"] = results["generic"]
        if results["bonded"]:
            infobox["augment_stat_text_bonded"] = results["bonded"]

        return True

    _type_soulcore = poe2_component(
        "SoulCores.dat64",
        columns=(
            Column("RequiredLevel", "required_level", when=positive),
            Column(
                "Limit",
                "augment_limit",
                lambda v: (
                    parser.process_keywords(v["Text"].format(v["Limit"]))
                    if v["Text"]
                    else v["Limit"]
                ),
                when=bool,
            ),
            Column(
                "Type",
                "augment_type_id",
                lambda v: game_id(v) if isinstance(v, dict) else v,
                when=bool,
            ),
            Column(
                "Type",
                "augment_type",
                lambda v: parser.strip_keywords(v["Name"]) if isinstance(v, dict) else v,
                when=bool,
            ),
        ),
        extra=_type_soulcore_extra,
    )

    def _type_uncutgem(self, infobox, base_item_type):
        class_id = game_id(base_item_type["ItemClass"])
        if class_id == "UncutSkillGemStackable":
            if "Quest" in game_id(base_item_type):
                desc_text = "SkillGemBlueTextNoLevel"
            else:
                desc_text = "SkillGemBlueText"
            help_text = "ItemDescriptionUncutSkillGem"
        elif class_id == "UncutSupportGemStackable":
            desc_text = "SupportGemBlueTextNoLevel"
            help_text = "ItemDescriptionUncutSupportGem"
        elif class_id == "UncutReservationGemStackable":
            desc_text = "PersistentBuffSkillGemBlueText"
            help_text = "ItemDescriptionUncutBuffGem"

        infobox["help_text"] = self.rr["ClientStrings.dat64"].index["Id"][help_text]["Text"]
        infobox["description"] = (
            self.rr["ClientStrings.dat64"].index["Id"][desc_text]["Text"].replace("{0}", "#")
        )

        return True

    """
    This defines the expected data elements for an item class.
    """
    _cls_map = {
        **dict.fromkeys(
            ("Amulet", "Ring", "Belt", "Quiver", "Wand", "Staff", "TrapTool"),
            (_type_inherent_skill, _type_level),
        ),
        **dict.fromkeys(
            ("Gloves", "Boots", "Body Armour", "Helmet", "Focus"),
            (_type_inherent_skill, _type_level, _type_attribute, _type_armour),
        ),
        "Shield": (_type_inherent_skill, _type_level, _type_attribute, _type_armour, _type_shield),
        "Buckler": (_type_inherent_skill, _type_level, _type_attribute, _type_armour, _type_shield),
        **dict.fromkeys(
            (
                "Claw",
                "Dagger",
                "One Hand Sword",
                "One Hand Axe",
                "One Hand Mace",
                "Bow",
                "Two Hand Sword",
                "Two Hand Axe",
                "Two Hand Mace",
                "Talisman",
                "FishingRod",
                "Warstaff",
                "Spear",
                "Crossbow",
                "Flail",
            ),
            (_type_inherent_skill, _type_level, _type_attribute, _type_weapon),
        ),
        "Sceptre": (_type_inherent_skill, _type_level, _type_spirit),
        **dict.fromkeys(
            ("LifeFlask", "ManaFlask", "UtilityFlask"),
            (_type_level, _type_flask, _type_flask_charges),
        ),
        "Active Skill Gem": (_skill_gem,),
        "Meta Skill Gem": (_skill_gem,),
        "Support Skill Gem": (_type_level, _skill_gem),
        **dict.fromkeys(
            ("UncutSkillGemStackable", "UncutSupportGemStackable", "UncutReservationGemStackable"),
            (_type_uncutgem,),
        ),
        **dict.fromkeys(
            (
                "Currency",
                "Omen",
                "IncubatorStackable",
                "BrequelFruit",
                "DivinationCard",
                "MapFragment",
                "Breachstone",
                "InstanceLocalItem",
            ),
            (_type_currency,),
        ),
        "StackableCurrency": (
            _type_currency,
            _type_tiered_currency,
            _type_essence,
            _type_liquid_emotion,
            _type_abyss_bones,
        ),
        "SoulCore": (_type_currency, _type_soulcore),
        "Map": (_type_map,),
        **dict.fromkeys(
            (
                "TowerAugmentation",
                "ExpeditionLogbook",
                "PinnacleKey",
                "UltimatumKey",
                "ItemisedSanctum",
                "Relic",
            ),
            (),
        ),
        "QuestItem": (_type_quest_item,),
    }

    _conflict_active_skill_gem_ids = frozenset(
        {
            "Metadata/Items/Gems/SkillGemArcticArmour",
            "Metadata/Items/Gems/SkillGemPhaseRun",
            "Metadata/Items/Gems/SkillGemLightningTendrils",
        }
    )

    def _conflict_active_skill_gems(self, infobox, base_item_type, rr, language):
        if game_id(base_item_type) not in self._conflict_active_skill_gem_ids:
            return None
        return base_item_type["Name"]

    def _conflict_quest_items(self, infobox, base_item_type, rr, language):
        qid = game_id(base_item_type).replace("Metadata/Items/QuestItems/Gallows/", "")

        # Map fragments from Act 4
        if qid.startswith("Act4/MapFragment"):
            qid = qid[-1]
            return "%s (%s)" % (
                base_item_type["Name"],
                self._LANG[language]["of"] % (qid, 4),
            )

        return

    def _conflict_name(self, infobox, base_item_type, rr, language):
        """Resolve the conflict by keeping the base item name."""
        return base_item_type["Name"]

    _conflict_resolver_map = {
        "Active Skill Gem": _conflict_active_skill_gems,
        "QuestItem": _conflict_quest_items,
        "MapFragment": _conflict_name,
        "DivinationCard": _conflict_name,
        "MiscMapItem": _conflict_name,
    }

    def _load_base_it(self, inherits: str):
        """Read one base .it file per run and reuse it for later items."""
        cache = getattr(self, "_base_it_by_inherits", None)
        if cache is None:
            cache = self._base_it_by_inherits = {}
        if inherits in cache:
            return cache[inherits]

        base_ot = ITFile(parent_or_file_system=self.file_system)
        try:
            base_ot.read(self.file_system.get_file(inherits + ".it"))
        except (FileNotFoundError, KeyError, OSError):
            console(
                f'Base .it file missing for "{inherits}"; rendering without it.',
                msg=Msg.warning,
            )
            base_ot = None
        cache[inherits] = base_ot
        return base_ot

    def _process_base_item_type(self, base_item_type, infobox):
        m_id = game_id(base_item_type)
        class_id = game_id(base_item_type["ItemClass"])

        infobox["rarity_id"] = "normal"

        # BaseItemTypes.dat
        infobox["name"] = base_item_type["Name"]
        infobox["class_id"] = class_id
        infobox["size_x"] = base_item_type["Width"]
        infobox["size_y"] = base_item_type["Height"]
        if base_item_type["FlavourText"]:
            infobox["flavour_text"] = parser.parse_and_handle_description_tags(
                rr=self.rr,
                text=base_item_type["FlavourText"]["Text"],
            )

        if class_id not in self._IGNORE_DROP_LEVEL_CLASSES:
            infobox["drop_level"] = self._DROP_LEVEL_BY_ID.get(m_id, base_item_type["DropLevel"])

        base_ot = self._load_base_it(base_item_type["InheritsFrom"])
        try:
            ot = self.it[m_id + ".it"]
        except FileNotFoundError:
            # Inherited item definitions need not have an item-specific file.
            ot = base_ot
        else:
            # If we did find an ot for the specific item, use it and add things from the base to it.
            if base_ot is not None:
                ot.merge(base_ot)

        if ot is not None and "enable_rarity" in ot.get("Mods", {}):
            infobox["drop_rarities_ids"] = ", ".join(ot["Mods"]["enable_rarity"])

        tags = [game_id(t) for t in base_item_type["TagsKeys"]]
        if ot is not None:
            tags += list(ot.get("Base", {}).get("tag", []))
        infobox["tags"] = ", ".join(tags)
        infobox["metadata_id"] = m_id

        description = ot.get("Stack", {}).get("function_text") if ot is not None else None
        if description:
            infobox["description"] = parser.process_keywords(
                self.rr["ClientStrings.dat64"].index["Id"][description]["Text"]
            )

        help_text = ot.get("Base", {}).get("description_text") if ot is not None else None
        if help_text:
            infobox["help_text"] = parser.process_keywords(
                "<br>".join(
                    self.rr["ClientStrings.dat64"].index["Id"][help_text]["Text"].splitlines()
                )
            )

        # Prepend charm slots implicit for belts
        if class_id == "Belt":
            self.rr["Mods.dat64"].ensure_index("Id")
            base_item_type["Implicit_Mods"].insert(
                0, self.rr["Mods.dat64"].index["Id"]["BeltImplicitCharmSlots3"]
            )

        for i, mod in enumerate(base_item_type["Implicit_Mods"]):
            infobox["implicit%s" % (i + 1)] = game_id(mod)

    def _export(self, parsed_args, items):
        self._parsed_args = parsed_args
        gem_inventory = getattr(parsed_args, "gem_inventory", False)
        if not gem_inventory:
            items = [item for item in items if not self._in_skip_list(item)]
        self._image_init(parsed_args)

        r = ExporterResult()
        self.num_processed = 0

        for base_item_type in items:
            if "[DNT" in base_item_type["Name"] or "[UNUSED" in base_item_type["Name"]:
                continue

            name = base_item_type["Name"]
            cls_id = game_id(base_item_type["ItemClass"])
            gem = cls_id in GEM_ITEM_CLASSES
            if gem and getattr(parsed_args, "exclude_gems", False):
                continue
            if not gem and name.startswith(("Runemastered", "Runeforged")):
                continue
            if gem and parsed_args.format != "template":
                raise ValueError(
                    "PoE 2 gems export only as compact Item wikitext; omit --format lua"
                )
            m_id = game_id(base_item_type)
            if not name:
                console(
                    f'ITEM_SKIP id="{m_id}" class="{cls_id}": empty item name',
                    msg=Msg.warning,
                )
                continue

            if not gem_inventory or getattr(parsed_args, "debug", False):
                self._print_item_rowid(len(items), base_item_type)

            base_fields = OrderedDict()
            self._process_base_item_type(base_item_type, base_fields)

            components = self._cls_map.get(cls_id, ())
            if getattr(self.specification, "poe2_patch", None) and cls_id in (
                "Sceptre",
                "Wand",
                "Staff",
            ):
                components = (*components, type(self)._type_attribute)
            for infobox in self._item_variants(base_fields, base_item_type, components, strict=gem):
                # handle items with duplicate name entries
                page = (
                    infobox["name"]
                    if gem_inventory
                    else self._process_name_conflicts(infobox, base_item_type, self._language)
                )
                if page is None:
                    continue
                if self._language != "English" and parsed_args.english_file_link:
                    icon = self._process_name_conflicts(infobox, base_item_type, "English")
                    if cls_id == "DivinationCard":
                        key = "card_art"
                    else:
                        key = "inventory_icon"

                    if icon:
                        infobox[key] = icon
                    else:
                        infobox[key] = self._english_reader()["BaseItemTypes.dat64"][
                            base_item_type.rowid
                        ]["Name"]

                inventory_icon = infobox.get("inventory_icon") or page
                if ":" in inventory_icon:
                    infobox["inventory_icon"] = inventory_icon.replace(":", "")

                cond = ItemWikiCondition(
                    data=compact_gem(infobox) if gem else infobox,
                    cmdargs=parsed_args,
                )

                wiki_page: list[WikiPageEntry] = [
                    {
                        "page": page,
                        "condition": cond,
                    }
                ]

                r.add_result(
                    text=cond,
                    out_file="item_%s.txt" % page,
                    wiki_page=None if gem else wiki_page,
                    wiki_message="Item exporter",
                )

                if parsed_args.store_images:
                    ddsfile = base_item_type["ItemVisualIdentity"]["DDSFile"]
                    if not ddsfile:
                        warnings.warn(
                            'Missing 2d art inventory icon for item "%s"' % base_item_type["Name"]
                        )
                        continue

                    self._write_dds(
                        data=self.file_system.get_file(ddsfile),
                        out_path=os.path.join(
                            self._img_path,
                            (infobox.get("inventory_icon") or page) + " inventory icon.dds",
                        ),
                        parsed_args=parsed_args,
                        process=self._get_icon_process(infobox, base_item_type),
                    )

                infobox.pop("gem_style", None)

        return r

    _resize_icon = _resize_item_icon

    def _get_icon_process(self, infobox: dict[str, str], base_item_type):
        comp = base_item_type["ItemVisualIdentityKey"]["Composition"]
        if comp == constants.ITEM_VISUAL_COMPOSITIONS.FLASK:

            def flask_icon_process(img: Image):
                return self._resize_icon(flask_icon(img, 105, 212))

            return flask_icon_process
        # if comp == constants.ITEM_VISUAL_COMPOSITIONS.GEM:
        #     return self._get_gem_icon_process(infobox)
        return self._resize_icon

    def _get_gem_icon_process(self, infobox: dict[str, str]):
        if "gem_style" not in infobox:
            return None
        style = infobox.pop("gem_style")

        def shade(base, style):
            attr_map = {
                "str": "strength",
                "dex": "dexterity",
                "int": "intelligence",
            }
            attrs = {k.lower(): int(infobox.get(f"{v}_percent", 0)) for k, v in attr_map.items()}
            attr = max(attrs, key=attrs.get)
            const = SHADE_LUT[(attr, style)]
            return _shade_gem(base, const)

        def process(img: Image):
            adorn = img.crop((0, 0, 78, 78))
            base = img.crop((2 * 78, 0, 3 * 78, 78))
            if style in (constants.GEM_STYLES.UNUSED_1, constants.GEM_STYLES.UNUSED_2):
                base = shade(base, style)
            ico = Image.alpha_composite(base, adorn)
            ico = self._resize_icon(ico)
            return ico

        return process

    _shade_sigil = _shade_map_sigil
