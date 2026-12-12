"""Wiki item exporter

https://poewiki.net
"""

import math
import os
import posixpath
import re
import warnings
from argparse import Namespace
from collections import OrderedDict
from collections.abc import Callable, MutableMapping, Sequence
from typing import ClassVar, Protocol, runtime_checkable

from PIL import Image
from PIL.Image import Image as PILImage

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.it import ITFile
from PyPoE.game.simulation.poe1_formulas import GemTypes, gem_stat_requirement
from PyPoE.wiki.arguments import BuilderOptions, add_item_filter_arguments
from PyPoE.wiki.columns import Column, joined_ids, name_of, positive, project, text_of
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import SHADE_LUT, _shade_gem, flask_icon
from PyPoE.wiki.images import _colorize_rgba as _colorize_rgba
from PyPoE.wiki.images import _resize_icon as _resize_item_icon
from PyPoE.wiki.items import ItemBuilder, poe1_component
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.item_constants import EXCLUSIONS, TITLES
from PyPoE.wiki.poe1.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import Row


@runtime_checkable
class GemAttribute(Protocol):
    """An attribute constant exposing its short code (``str``/``dex``/``int``)."""

    abbr_lower: str


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        # all items
        "aliases",
        "quality",
        # Icons & Visuals
        "inventory_icon",
        "alternate_art_inventory_icons",
        "frame_type",
        "influences",
        "card_effects",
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
        # MTX Categorization
        "cosmetic_type",
        # Version information
        "release_version",
        "removal_version",
        # Heist
        "heist_target",
        # Sentinels
        "sentinel_monster",
        "sentinel_monster_level",
    )

    COPY_MATCH = re.compile(
        r"^(quest_reward|recipe|sell_price|(?:enchantment|implicit)[0-9]+_(?:text|random_list)).*",
        re.UNICODE,
    )

    NAME = "Item"
    INDENT = 40
    ADD_INCLUDE = False


class ItemWikiCondition(WikiCondition):
    NAME = "Item"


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


class ItemsParser(ItemBuilder[ExporterResult], parser.BaseParser):
    _regex_format: ClassVar[re.Pattern[str]] = re.compile(
        r"(?P<index>x|y|z)" r"(?:[\W]*)" r"(?P<tag>%|second)", re.IGNORECASE
    )

    # Core files we need to load
    _files: ClassVar[list[str]] = [
        "BaseItemTypes.datc64",
    ]

    # Core translations we need
    _translations: ClassVar[list[str]] = [
        "stat_descriptions.csd",
        "gem_stat_descriptions.csd",
        "skill_stat_descriptions.csd",
        "active_skill_gem_stat_descriptions.csd",
    ]

    # Item inventory icons are scaled down so that this is the largest dimension
    _ICON_MAX_DIMENSION: ClassVar[int] = 312

    _IGNORE_DROP_LEVEL_CLASSES = (
        "HideoutDoodad",
        "Microtransaction",
        "InstanceLocalItem",
    )

    _DROP_DISABLED_ITEMS_BY_ID = set()  # Leave empty

    _titles = TITLES
    _exclusions = EXCLUSIONS

    _LANG = {
        "English": {
            "decoration": "%s (%s %s decoration)",
            "decoration_wounded": "%s (%s %s decoration, Wounded)",
            "of": "%s of %s",
            "descent": "Descent",
        },
    }

    _PLACEHOLDER_IMAGES = {"Art/2DItems/Hideout/HideoutPlaceholder.dds"}

    _language: str
    rr2: RelationalReader | None

    def __init__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
    ) -> None:
        super().__init__(base_path=base_path, parsed_args=parsed_args)
        self.parsed_args = None
        self._language = get_language()
        if self._language != "English":
            self.rr2 = RelationalReader(
                path_or_file_system=self.file_system,
                files=["BaseItemTypes.dat64"],
                read_options={
                    "use_dat_value": False,
                    "auto_build_index": True,
                },
                raise_error_on_missing_relation=False,
                language=Language("English"),
            )
        else:
            self.rr2 = None

    def _tattoo(self, infobox: OrderedDict, base_item_type):
        if "BaseItemTypesKey" not in self.rr["PassiveSkillTattoos.dat64"].index:
            self.rr["PassiveSkillTattoos.dat64"].build_index("BaseItemTypesKey")
        data = next(
            iter(self.rr["PassiveSkillTattoos.dat64"].index["BaseItemTypesKey"][base_item_type]),
            None,
        )
        if not data:
            return True
        try:
            set = data["Set"]
            override = data["Override"]

            def format(*vals):
                return " ".join("{{c|" + fmt + "|" + str(val) + "}}" for fmt, val in vals)

            target = f"{set['Qualifier']} {set['Name']}" if set["Qualifier"] else set["Name"]
            infobox["tattoo_target"] = target
            infobox["tattoo_tribe"] = data["Tribe"]
            if override["Limit"]:
                infobox["tattoo_limit"] = override["Limit"]["Description"]
            if override["RequiresAdjacent"]:
                infobox["tattoo_min_adjacent"] = override["RequiresAdjacent"]
            if override["MaxAdjacent"]:
                infobox["tattoo_max_adjacent"] = override["MaxAdjacent"]
            stats = [game_id(s) for s in override["Stats"]]
            tr = self.tc["stat_descriptions.csd"].get_translation(
                stats,
                override["StatValues"],
                full_result=True,
                lang=self._language,
            )
            lines = [" ".join(line.splitlines()) for line in tr.lines]
            if override["Effect"]:
                skill = override["Effect"]["GrantedEffect"]
                infobox["tattoo_skill_id"] = game_id(skill)
            stat_text = "<br>".join(
                parser.make_inter_wiki_links(parser.process_keywords(line)) for line in lines
            )
            infobox["description"] = stat_text
        except KeyError:
            return False
        return True

    def _allflame_ember(self, infobox: OrderedDict, base_item_type):
        if "Item" not in self.rr["ItemisedNecropolisPacks.dat64"].index:
            self.rr["ItemisedNecropolisPacks.dat64"].build_index("Item")
        if "NecropolisPack" not in self.rr["MonsterPacks.dat64"].index:
            self.rr["MonsterPacks.dat64"].build_index("NecropolisPack")
        data = self.rr["ItemisedNecropolisPacks.dat64"].index["Item"][base_item_type.rowid]
        monster_packs = self.rr["MonsterPacks.dat64"].index["NecropolisPack"][data["Pack"]]
        if not data:
            return True
        try:
            min_packsize = math.inf
            max_packsize = -math.inf
            boss_chance = 0
            total_weight = 0
            for pack in monster_packs:
                weight = pack["Data0"][0]
                max_boss = pack["BossMonsterCount"]
                min_boss = max_boss if pack["BossMonsterSpawnChance"] == 100 else 0
                min_packsize = min(min_packsize, pack["Unknown0"] + pack["Unknown1"] + min_boss)
                max_packsize = max(max_packsize, pack["Unknown0"] + pack["Unknown2"] + max_boss)
                total_weight = total_weight + weight
                boss_chance = boss_chance + weight * pack["BossMonsterSpawnChance"]

            infobox["description"] = "<br>".join(data["Description"].splitlines())
            infobox["pack_id"] = game_id(data["Pack"])
            if not math.isinf(min_packsize):
                infobox["pack_min_size"] = min_packsize
            if not math.isinf(max_packsize):
                infobox["pack_max_size"] = max_packsize
            infobox["pack_leader_chance"] = boss_chance = boss_chance / total_weight

        except KeyError:
            return False
        return True

    _GEM_OVERLAY_MAP: ClassVar[dict[int, str]] = {
        constants.GEM_STYLES.TRARTHAN: "Art/2DItems/Gems/Overlays/Sparklebackground.dds",
        constants.GEM_STYLES.EXCEPTIONAL: "Art/2DItems/Gems/Overlays/ExceptionalSupportGemOverlay.dds",
    }

    def _type_gem(self, infobox: OrderedDict, base_item_type):
        try:
            skill_gem = self.rr["SkillGems.dat64"].index["BaseItemTypesKey"][base_item_type.rowid]
        except KeyError:
            return False

        result = []
        for gem_effect in skill_gem["GemEffects"]:
            copy = infobox.copy()
            if self._gem_effect(copy, base_item_type, skill_gem, gem_effect):
                result.append(copy)

        return result

    def _gem_effect(self, infobox: OrderedDict, base_item_type, skill_gem, gem_effect):
        parsed_args = self.parsed_args
        ge_name = gem_effect["Name"]
        if "[DNT" in ge_name:
            return False
        if skill_gem["IsVaalVariant"]:
            infobox["is_vaal_skill_gem"] = True
            # Do not export transfigured Vaal skill gems
            if gem_effect["ItemColor"] != constants.GEM_STYLES.DEFAULT:
                return False
        if skill_gem["VaalVariant_BaseItemTypesKey"]:
            infobox["vaal_variant_id"] = game_id(skill_gem["VaalVariant_BaseItemTypesKey"])
        if skill_gem["AwakenedVariant"]:
            infobox["awakened_variant_id"] = game_id(
                skill_gem["AwakenedVariant"]["BaseItemTypesKey"]
            )
        if skill_gem["RegularVariant"]:
            infobox["regular_variant_id"] = game_id(skill_gem["RegularVariant"]["BaseItemTypesKey"])
        if ge_name:
            # A gem effect with a given name indicates that this gem is a variant
            # derived from the base gem. These include transfigured skill gems.
            infobox["name"] = ge_name
            infobox["base_item_id"] = infobox.pop("metadata_id")

        infobox["gem_tags"] = parser.strip_keywords(
            ", ".join([gt["Tag"] for gt in gem_effect["GemTags"] if gt["Tag"]])
        )

        # Skill IDs
        primary_ge = gem_effect["GrantedEffect"]
        infobox["skill_id"] = game_id(primary_ge)
        if gem_effect["GrantedEffectHardmode"]:
            infobox["ruthless_skill_id"] = game_id(gem_effect["GrantedEffectHardmode"])
        if gem_effect["GrantedEffect2"]:
            infobox["secondary_skill_id"] = game_id(gem_effect["GrantedEffect2"])
        if gem_effect["GrantedEffect2Hardmode"]:
            infobox["ruthless_secondary_skill_id"] = game_id(gem_effect["GrantedEffect2Hardmode"])

        # Level requirements
        if "GrantedEffect" not in self.rr["GrantedEffectsPerLevel.dat64"].index:
            self.rr["GrantedEffectsPerLevel.dat64"].build_index("GrantedEffect")
        ge_per_lvl = self.rr["GrantedEffectsPerLevel.dat64"].index["GrantedEffect"][primary_ge]
        # The level requirement is a float, so we need to cast it to int
        infobox["required_level"] = int(ge_per_lvl[0]["PlayerLevelReq"])
        for i, row in enumerate(ge_per_lvl):
            # Issue warning if level requirement is not a whole number
            if row["PlayerLevelReq"] % 1 != 0:
                console(
                    f"{game_id(primary_ge)} level requirement for level {i} is {row['PlayerLevelReq']}",
                    msg=Msg.warning,
                )
            req_lvl = int(row["PlayerLevelReq"])
            infobox["level%s_level_requirement" % (i + 1)] = req_lvl

        # Experience
        exp_type = skill_gem["ItemExperienceType"]
        if "ItemExperienceType" not in self.rr["ItemExperiencePerLevel.dat64"].index:
            self.rr["ItemExperiencePerLevel.dat64"].build_index("ItemExperienceType")
        exp_per_lvl = self.rr["ItemExperiencePerLevel.dat64"].index["ItemExperienceType"][exp_type]
        max_level = 1
        if len(exp_per_lvl) > 0:
            for i, row in enumerate(exp_per_lvl):
                infobox["level%s_experience" % (i + 1)] = row["Experience"]
                max_level = row["ItemCurrentLevel"]
        else:
            console(
                'No experience progression found for "%s" - assuming max level 1'
                % (ge_name or base_item_type["Name"]),
                msg=Msg.warning,
            )

        # Attribute requirements
        if game_id(base_item_type["ItemClassesKey"]) == "Active Skill Gem":
            gtype = GemTypes.active
        elif game_id(base_item_type["ItemClassesKey"]) == "Support Skill Gem":
            gtype = GemTypes.support
        attr_weights = {
            "strength": skill_gem["StrengthRequirementPercent"],
            "dexterity": skill_gem["DexterityRequirementPercent"],
            "intelligence": skill_gem["IntelligenceRequirementPercent"],
        }
        # max_level+1 for being able to corrupt gems to +1 level
        for i in range(0, max_level + 1):
            prefix = "level%s_" % (i + 1)
            for k, v in attr_weights.items():
                try:
                    infobox[f"{prefix}{k}_requirement"] = gem_stat_requirement(
                        level=infobox[prefix + "level_requirement"],
                        gtype=gtype,
                        multi=v,
                    )
                except ValueError as e:
                    warnings.warn(str(e))
                except KeyError:
                    console(
                        'Missing level requirements for skill gem "%s" - Item will be skipped'
                        % (ge_name or base_item_type["Name"]),
                        msg=Msg.warning,
                    )
                    return False

        # Skill icons
        act_skill = primary_ge["ActiveSkill"]
        if act_skill:
            skill_name = act_skill["DisplayedName"]
            base_skill_name = (
                act_skill["TransfigureBase"]["DisplayedName"]
                if act_skill["TransfigureBase"]
                else skill_name
            )
            skill_icon = act_skill["Icon_DDSFile"]
            base_skill_icon = (
                act_skill["TransfigureBase"]["Icon_DDSFile"]
                if act_skill["TransfigureBase"]
                else skill_icon
            )
            icon_name = skill_name if skill_icon != base_skill_icon else base_skill_name
            if parsed_args.store_images:
                if skill_icon:
                    self._write_dds(
                        data=self.file_system.get_file(skill_icon),
                        out_path=os.path.join(
                            self._img_path,
                            "%s skill icon.dds" % (icon_name or base_item_type["Name"]),
                        ),
                        parsed_args=parsed_args,
                    )

        # Used later for shading the gem icon
        if parsed_args.store_images:
            infobox["primary_attribute"] = gem_effect["GrantedEffect"]["Attribute"]
            infobox["gem_style"] = gem_effect["ItemColor"]

        return True

    def _type_level(self, infobox, base_item_type):
        infobox["required_level"] = base_item_type["DropLevel"]
        return True

    _type_attribute = poe1_component(
        "ComponentAttributeRequirements.dat64",
        source="Id",
        columns=(
            Column("ReqStr", "required_strength", when=positive),
            Column("ReqDex", "required_dexterity", when=positive),
            Column("ReqInt", "required_intelligence", when=positive),
        ),
    )

    _type_armour = poe1_component(
        "ArmourTypes.dat64",
        columns=(
            Column("ArmourMin", "armour_min", when=positive),
            Column("ArmourMax", "armour_max", when=positive),
            Column("EvasionMin", "evasion_min", when=positive),
            Column("EvasionMax", "evasion_max", when=positive),
            Column("EnergyShieldMin", "energy_shield_min", when=positive),
            Column("EnergyShieldMax", "energy_shield_max", when=positive),
            Column("IncreasedMovementSpeed", "movement_speed", when=lambda v: v != 0),
            Column("WardMin", "ward_min", when=lambda v: v != 0),
            Column("WardMax", "ward_max", when=lambda v: v != 0),
        ),
    )

    _type_shield = poe1_component(
        "ShieldTypes.dat64",
        columns=(Column("Block", "block"),),
    )

    def _apply_flask_buffs(self, infobox, base_item_type, flasks):
        for i, value in enumerate(flasks["BuffStatValues"], start=1):
            infobox["buff_value%s" % i] = value

        if flasks["BuffDefinitionsKey"]:
            stats = [game_id(s) for s in flasks["BuffDefinitionsKey"]["StatsKeys"]] + [
                game_id(s) for s in flasks["BuffDefinitionsKey"]["Binary_StatsKeys"]
            ]
            values = flasks["BuffStatValues"] + [
                1 for _ in flasks["BuffDefinitionsKey"]["Binary_StatsKeys"]
            ]
            tr = self.tc["stat_descriptions.csd"].get_translation(
                stats,
                values,
                full_result=True,
                lang=self._language,
            )
            infobox["buff_stat_text"] = "<br>".join(
                parser.make_inter_wiki_links(parser.process_keywords(line)) for line in tr.lines
            )

    _type_flask = poe1_component(
        "Flasks.dat64",
        columns=(
            Column("LifePerUse", "flask_life", when=positive),
            Column("ManaPerUse", "flask_mana", when=positive),
            Column("RecoveryTime", "flask_duration", lambda v: f"{v / 10:n}", when=positive),
            Column("BuffDefinitionsKey", "buff_id", game_id, when=bool),
        ),
        extra=_apply_flask_buffs,
    )

    _type_flask_charges = poe1_component(
        "ComponentCharges.dat64",
        source="Id",
        columns=(
            Column("MaxCharges", "charges_max"),
            Column("PerCharge", "charges_per_use"),
        ),
    )

    _type_weapon = poe1_component(
        "WeaponTypes.dat64",
        columns=(
            Column("Critical", "critical_strike_chance", lambda v: f"{v / 100:n}"),
            Column("Speed", "attack_speed", lambda v: f"{round(1000 / v, 2):n}"),
            Column("DamageMin", "physical_damage_min"),
            Column("DamageMax", "physical_damage_max"),
            Column("RangeMax", "weapon_range", lambda v: f"{v / 10:n}"),
        ),
    )

    _type_quest_item = poe1_component(
        "QuestItems.dat64",
        key="Item",
        columns=(
            Column(
                "HelpText", "help_text", lambda v: "<br>".join(v["Text"].splitlines()), when=bool
            ),
            Column("Description", "description", text_of, when=bool),
        ),
        missing="ignore",
    )

    def _currency_extra(self, infobox, base_item_type, currency):
        if infobox.get("description"):
            infobox["description"] = parser.process_keywords(
                "<br>".join(self._format_description_tags(infobox["description"]).splitlines())
            )
            # Incubators have a numerical placeholder
            if game_id(base_item_type["ItemClassesKey"]) == "IncubatorStackable":
                infobox["description"] = infobox["description"].replace("{0}", "#")
        return True

    _type_currency = poe1_component(
        "CurrencyItems.dat64",
        columns=(
            Column("StackSize", "stack_size"),
            Column("Description", "description", when=bool),
            Column(
                "Directions",
                "help_text",
                lambda v: parser.process_keywords("<br>".join(v.splitlines())),
                when=bool,
            ),
            Column("CurrencyTab_StackSize", "stack_size_currency_tab", when=positive),
        ),
        extra=_currency_extra,
        missing="warn",
    )

    _COSMETIC_NAME_MAP = {
        "English": {
            "Skin Transfer": {"cosmetic_type": "Consumable"},
            "Vanishing Dye": {"cosmetic_type": "Miscellaneous"},
            "Invisible Buff Effect": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Buff",
            },
        }
    }

    _COSMETIC_TYPE_MAP = {
        "English": {
            "Blink and Mirror Arrow Skin": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Blink Arrow,Mirror Arrow",
            },
            "Blink Mirror Arrow Skin": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Blink Arrow,Mirror Arrow",
            },
            "Orb Void Sphere Skin": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Void Sphere",
            },
            "Oblivion Fireball Skin": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Fireball",
            },
            "Arctic Glacial Cascade": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Glacial Cascade",
            },
            "Summon Raging Spirits Skin": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Summon Raging Spirit",
            },
            "Artillery Ballis Skin": {
                "cosmetic_type": "Skill Gem Effect",
                "cosmetic_target": "Artillery Ballista",
            },
            "Banner Skin": {"cosmetic_type": "Skill Gem Effect", "cosmetic_target": "Banner"},
            "Offering Skin": {"cosmetic_type": "Skill Gem Effect", "cosmetic_target": "Offering"},
            "Quiver Skin": {"cosmetic_type": "Weapon Skin", "cosmetic_target": "Quiver"},
            "Apparition Effect": {"cosmetic_type": "Apparition"},
            "Amulet Effect": {"cosmetic_type": "Apparition"},
            "Consumable Effect": {"cosmetic_type": "Consumable"},
            "Charge Skin": {"cosmetic_type": "Alternate Charge Skin"},
            "Cursor Skin": {"cosmetic_type": "Cursor"},
            "Footprints Effect": {"cosmetic_type": "Footprints"},
            "Boots Modifier": {"cosmetic_type": "Footprints"},
            "Flask Effect": {"cosmetic_type": "Flask Skin"},
            "Life Flask Skin": {"cosmetic_type": "Flask Skin", "cosmetic_target": "Life Flask"},
            "Mana Flask Skin": {"cosmetic_type": "Flask Skin", "cosmetic_target": "Mana Flask"},
            "Utility Flask Skin": {
                "cosmetic_type": "Flask Skin",
                "cosmetic_target": "Utility Flask",
            },
            "Quicksilver Flask Effect": {
                "cosmetic_type": "Flask Skin",
                "cosmetic_target": "Quicksilver Flask",
            },
            "Weapon Modifier": {"cosmetic_type": "Weapon Added Effect"},
            "Finisher Effect": {"cosmetic_type": "Weapon Added Effect"},
            "Body Armour Skin": {"cosmetic_type": "Armour Skin"},
            "Body Armour Attachment": {"cosmetic_type": "Armour Attachment"},
            "Helmet Skin and Attachment": {"cosmetic_type": "Helmet Skin / Attachment"},
            "Portal Modification": {"cosmetic_type": "Portal"},
            "Portrait Frame Modification": {"cosmetic_type": "Social Frame"},
        }
    }

    _COSMETIC_ITEM_CLASS_MAP = {
        "English": {
            "Body Armour": "Armour Skin",
            "Jewel": "Passive Jewel Skin",
            "Active Skill Gem": "Skill Gem Effect",
            "Support Skill Gem": "Skill Gem Effect",
            "Claw": "Weapon Skin",
            "Dagger": "Weapon Skin",
            "Rune Dagger": "Weapon Skin",
            "Wand": "Weapon Skin",
            "Axe": "Weapon Skin",
            "Mace": "Weapon Skin",
            "Sword": "Weapon Skin",
            "One Hand Sword": "Weapon Skin",
            "Thrusting One Hand Sword": "Weapon Skin",
            "One Hand Axe": "Weapon Skin",
            "One Hand Mace": "Weapon Skin",
            "Sceptre": "Weapon Skin",
            "Bow": "Weapon Skin",
            "Staff": "Weapon Skin",
            "Two Hand Sword": "Weapon Skin",
            "Two Hand Axe": "Weapon Skin",
            "Two Hand Mace": "Weapon Skin",
            "Warstaff": "Weapon Skin",
            "FishingRod": "Weapon Skin",
        }
    }

    def _cosmetics_extra(self, infobox: dict[str, str], *_):
        if "cosmetic_type" not in infobox:
            return

        if infobox["name"] in self._COSMETIC_NAME_MAP[self._language]:
            infobox.update(self._COSMETIC_NAME_MAP[self._language][infobox["name"]])
            return

        cosmetic_type = infobox["cosmetic_type"].replace(" Of ", " of ").replace("  ", " ")

        if cosmetic_type in self._COSMETIC_TYPE_MAP[self._language]:
            infobox.update(self._COSMETIC_TYPE_MAP[self._language][cosmetic_type])
            return

        if "Name" not in self.rr["MicrotransactionCategory.dat64"].index:
            self.rr["MicrotransactionCategory.dat64"].build_index("Name")
        categories = self.rr["MicrotransactionCategory.dat64"].index["Name"]

        if cosmetic_type not in categories:
            for unique in self.rr["UniqueStashLayout.dat64"]:
                unique_name = unique["WordsKey"]["Text"]
                if unique_name in cosmetic_type or unique_name.replace("The ", "") in cosmetic_type:
                    item_class = unique["UniqueStashTypesKey"]["Name"]
                    unique_type = self._COSMETIC_ITEM_CLASS_MAP[self._language].get(
                        item_class,
                        item_class + " Skin",
                    )

                    if unique_type not in categories:
                        console(
                            f'invalid unique type "{unique_type}" for {infobox["name"]}',
                            msg=Msg.warning,
                        )
                    else:
                        infobox["cosmetic_type"] = unique_type
                        infobox["cosmetic_target"] = unique_name
                        return

            target = cosmetic_type.replace(" Skin", "").replace(" Effect", "")
            suffix = cosmetic_type.replace(target, "")
            if "Name" not in self.rr["BaseItemTypes.dat64"].index:
                self.rr["BaseItemTypes.dat64"].ensure_index("Name")
            item_index = self.rr["BaseItemTypes.dat64"].index["Name"]
            item_type = next(
                (
                    self._COSMETIC_ITEM_CLASS_MAP[self._language].get(
                        game_id(i["ItemClassesKey"]),
                        i["ItemClassesKey"]["ItemClassCategory"]["Text"] + suffix,
                    )
                    for i in (
                        item_index[target]
                        or item_index[target + " Support"]
                        or item_index[target + " Trap"]
                        or item_index["Summon " + target]
                    )
                    if i["ItemClassesKey"] and game_id(i["ItemClassesKey"]) != "Microtransaction"
                ),
                None,
            )
            if item_type:
                if item_type not in categories:
                    console(
                        f'invalid item type "{item_type}" for {infobox["name"]}', msg=Msg.warning
                    )
                else:
                    infobox["cosmetic_type"] = item_type
                    infobox["cosmetic_target"] = target
                    return

            for tag in self.rr["GemTags.dat64"]:
                if tag["Tag"] and tag["Tag"] + " Skin" in cosmetic_type:
                    infobox["cosmetic_type"] = "Skill Gem Effect"
                    infobox["cosmetic_target"] = tag["Tag"]
                    return

            console(
                f'unknown cosmetic category "{infobox["cosmetic_type"]}" for {infobox["name"]}',
                msg=Msg.warning,
            )
            del infobox["cosmetic_type"]

    _type_microtransaction = poe1_component(
        "CurrencyItems.dat64",
        columns=(),
        extra=_cosmetics_extra,
    )

    _type_hideout_doodad = poe1_component(
        "HideoutDoodads.dat64",
        columns=(
            Column("IsNonMasterDoodad", "is_master_doodad", lambda v: not v),
            Column("Variation_AOFiles", "variation_count", lambda v: len(v)),
        ),
    )

    def _map_fragment_extra(self, infobox, base_item_type, map_fragment):
        if map_fragment["ModsKeys"]:
            i = 1
            while infobox.get("map_fragment_bonus%s" % i) is not None:
                i += 1
            for mod in map_fragment["ModsKeys"]:
                infobox["map_fragment_bonus%s" % i] = game_id(mod)
                i += 1

    _type_map_fragment = poe1_component(
        "MapFragmentMods.dat64",
        columns=(Column("MapFragmentLimit", "map_fragment_limit"),),
        extra=_map_fragment_extra,
        missing="ignore",
    )

    def _essence_extra(self, infobox, base_item_type, essence):
        infobox["is_essence"] = True

        #
        # Essence description
        #
        def get_str(k):
            return self.rr["ClientStrings.dat64"].index["Id"]["EssenceCategory%s" % k]["Text"]

        essence_categories = OrderedDict(
            (
                (
                    None,
                    ("OneHandWeapon", "TwoHandWeapon"),
                ),
                (
                    "MeleeWeapon",
                    (),
                ),
                (
                    "RangedWeapon",
                    ("Wand", "Bow"),
                ),
                (
                    "Weapon",
                    ("TwoHandMeleeWeapon",),
                ),
                ("Armour", ("Gloves", "Boots", "BodyArmour", "Helmet", "Shield")),
                ("Quiver", ()),
                ("Jewellery", ("Amulet", "Ring", "Belt")),
            )
        )

        out = []

        if essence["ItemLevelRestriction"] != 0:
            out.append(
                self.rr["ClientStrings.dat64"]
                .index["Id"]["EssenceModLevelRestriction"]["Text"]
                .replace("{0}", str(essence["ItemLevelRestriction"]))
            )
            out[-1] += "<br>"

        def add_line(text, mod):
            nonlocal out
            out.append("%s: %s" % (text, "<br>".join(self._get_stats(mod=mod))))

        item_mod = essence["Display_Items_ModsKey"]

        for category, rows in essence_categories.items():
            if category is None:
                category_mod = None
            else:
                category_mod = essence["Display_%s_ModsKey" % category]

            cur = len(out)
            for row_key in rows:
                mod = essence["Display_%s_ModsKey" % row_key]
                if mod is None:
                    continue
                if mod == category_mod:
                    continue
                if mod == item_mod:
                    continue

                add_line(get_str(row_key), mod)

            if category_mod is not None and category_mod != item_mod:
                text = get_str(category)
                if cur != len(out):
                    text = get_str("Other").replace("{0}", text)
                add_line(text, category_mod)

        if item_mod:
            # TODO: Can't find items in clientstrings
            add_line(get_str("Other").replace("{0}", "Items"), item_mod)

        infobox["description"] += "<br>" + "<br>".join(out)

        return True

    _type_essence = poe1_component(
        "Essences.dat64",
        columns=(
            Column("DropLevel", "drop_level", lambda v: v[0], when=bool),
            Column("ItemLevelRestriction", "essence_level_restriction", when=positive),
            Column("Level", "essence_level", when=positive),
            Column("EssenceTypeKey", "essence_type", lambda v: v["EssenceType"]),
            Column("EssenceTypeKey", "essence_category", lambda v: v["WordsKey"]["Text"]),
            Column("Monster_ModsKeys", "essence_monster_modifier_ids", joined_ids, when=bool),
        ),
        extra=_essence_extra,
        missing="ignore",
    )

    _type_blight_item = poe1_component(
        "BlightCraftingItems.dat64",
        columns=(Column("Tier", "blight_item_tier"),),
        missing="ignore",
    )

    _type_labyrinth_trinket = poe1_component(
        "LabyrinthTrinkets.dat64",
        columns=(Column("Buff_BuffDefinitionsKey", "description", lambda v: v["Description"]),),
    )

    _type_incubator = poe1_component(
        "Incubators.dat64",
        columns=(Column("Description", "incubator_effect", lambda v: v),),
    )

    def _harvest_seed_extra(self, infobox, base_item_type, harvest_object):
        if not self.rr["HarvestSeedTypes.dat64"].index.get("HarvestObjectsKey"):
            self.rr["HarvestSeedTypes.dat64"].build_index("HarvestObjectsKey")

        harvest_seed = self.rr["HarvestSeedTypes.dat64"].index["HarvestObjectsKey"][
            harvest_object.rowid
        ]

        infobox.update(
            project(
                harvest_seed,
                (
                    Column("Text", "seed_effect"),
                    Column("Tier", "seed_tier"),
                    Column("GrowthCycles", "seed_growth_cycles"),
                    Column(
                        "RequiredNearbySeed_Tier", "seed_required_nearby_seed_tier", when=positive
                    ),
                    Column(
                        "RequiredNearbySeed_Amount",
                        "seed_required_nearby_seed_amount",
                        when=positive,
                    ),
                    Column(
                        "WildLifeforceConsumedPercentage",
                        "seed_consumed_wild_lifeforce_percentage",
                        when=positive,
                    ),
                    Column(
                        "VividLifeforceConsumedPercentage",
                        "seed_consumed_vivid_lifeforce_percentage",
                        when=positive,
                    ),
                    Column(
                        "PrimalLifeforceConsumedPercentage",
                        "seed_consumed_primal_lifeforce_percentage",
                        when=positive,
                    ),
                    Column(
                        "HarvestCraftOptionsKeys",
                        "seed_granted_craft_option_ids",
                        lambda v: ",".join([game_id(k) for k in v]),
                        when=bool,
                    ),
                ),
            )
        )

        return True

    _type_harvest_seed = poe1_component(
        "HarvestObjects.dat64",
        columns=(Column("ObjectType", "seed_type_id", lambda v: v.name.lower()),),
        extra=_harvest_seed_extra,
    )

    def _harvest_plant_booster_extra(self, infobox, base_item_type, harvest_object):
        if not self.rr["HarvestSeedTypes.dat64"].index.get("HarvestObjectsKey"):
            self.rr["HarvestSeedTypes.dat64"].build_index("HarvestObjectsKey")

        harvest_plant_booster = self.rr["HarvestPlantBoosters.dat64"].index["HarvestObjectsKey"][
            harvest_object.rowid
        ]

        infobox.update(
            project(
                harvest_plant_booster,
                (
                    Column("Radius", "plant_booster_radius"),
                    Column("Lifeforce", "plant_booster_lifeforce", when=positive),
                    Column(
                        "AdditionalCraftingOptionsChance",
                        "plant_booster_additional_crafting_options",
                        when=positive,
                    ),
                    Column("RareExtraChances", "plant_booster_extra_chances", when=positive),
                ),
            )
        )

        return True

    _type_harvest_plant_booster = poe1_component(
        "HarvestObjects.dat64",
        columns=(),
        extra=_harvest_plant_booster_extra,
    )

    def _determine_heist_objective_value(self, objective):
        value = None
        for row in self.rr["HeistObjectiveValueDescriptions.dat64"]:
            value = row["Description"]
            if row["ValueMultiLessThan"] > objective["ValueMulti"]:
                break
        return value

    def _heist_objective_extra(self, infobox, base_item_type, objective):
        value = self._determine_heist_objective_value(objective)
        if value:
            infobox["heist_target_value"] = value
        return True

    _type_heist_objective = poe1_component(
        "HeistObjectives.dat64",
        key="BaseItemType",
        columns=(
            Column("Client", "heist_client", when=bool),
            Column("ValueMulti", "heist_target_value_multi", lambda v: f"{v:n}", when=positive),
        ),
        extra=_heist_objective_extra,
        missing="ignore",
    )

    def _heist_quest_contract_extra(self, infobox, base_item_type, quest_contract):
        objective = quest_contract["HeistObjectivesKey"]
        if objective["Client"]:
            infobox["heist_client"] = objective["Client"]
        target = objective["BaseItemType"]
        infobox["heist_target"] = target["Name"]
        value = self._determine_heist_objective_value(objective)
        if value:
            infobox["heist_target_value"] = value
        if target["FlavourTextKey"]:
            infobox["flavour_text"] = "<br>".join(
                self._format_description_tags(target["FlavourTextKey"]["Text"]).splitlines()
            )
        return True

    _heist_quest_contract = poe1_component(
        "HeistQuestContracts.dat64",
        key="HeistContractsKey",
        columns=(
            Column("HeistJobsKey", "heist_required_job_id", game_id, when=bool),
            Column("JobLevel", "heist_required_job_level", when=positive),
            Column(
                "HeistNPCsKey",
                "heist_required_member",
                lambda v: ", ".join(npc["Name"] for npc in v),
                when=bool,
            ),
        ),
        extra=_heist_quest_contract_extra,
        missing="ignore",
    )

    _type_heist_contract = poe1_component(
        "HeistContracts.dat64",
        columns=(Column("HeistAreasKey", "heist_area_id", game_id),),
        extra=_heist_quest_contract,
        missing="ignore",
    )

    _type_heist_equipment = poe1_component(
        "HeistEquipment.dat64",
        columns=(
            Column("RequiredJob_HeistJobsKey", "heist_required_job_id", game_id, when=bool),
            Column("RequiredLevel", "heist_required_job_level", when=positive),
        ),
    )

    _type_corpse = poe1_component(
        "ItemisedCorpse.dat64",
        key="BaseItem",
        columns=(
            Column("MonsterVariety", "monster_id", game_id, when=bool),
            Column(
                "MonsterAbilities",
                "monster_abilities",
                lambda v: "<br>".join(str(v).splitlines()),
                when=bool,
            ),
            Column("MonsterCategory", "monster_category", name_of, when=bool),
        ),
    )

    _type_tincture = poe1_component(
        "Tinctures.dat64",
        key="BaseItem",
        columns=(
            Column("DebuffInterval", "tincture_mana_burn", lambda v: f"{v / 1000:n}", when=bool),
            Column("Cooldown", "tincture_cooldown", lambda v: f"{v / 1000:n}", when=bool),
        ),
    )

    _type_sentinel = poe1_component(
        "DroneBaseTypes.dat64",
        key="BaseType",
        columns=(
            Column("Charges", "sentinel_charge", when=bool),
            Column("Duration", "sentinel_duration", when=bool),
            Column("EnemyLimit", "sentinel_empowers", when=bool),
            Column("Empowerment", "sentinel_empowerment", when=bool),
        ),
    )

    def _type_graft(self, infobox, base_item_type):
        if "BaseItemType" not in self.rr["BrequelGraftTypes.dat64"].index:
            self.rr["BrequelGraftTypes.dat64"].build_index("BaseItemType")
        graft = self.rr["BrequelGraftTypes.dat64"].index["BaseItemType"][base_item_type.rowid]
        if graft["SkillGem"]:
            for gem_effect in graft["SkillGem"]["GemEffects"]:
                infobox["graft_skill_id"] = game_id(gem_effect["GrantedEffect"])
                break
        return True

    def _divination_card_extra(self, infobox, base_item_type, divcard):
        parsed_args = self.parsed_args

        # Save card art
        if parsed_args.store_images:

            def process(img: PILImage) -> PILImage:
                img = img.crop((0, 0, 390, 280))
                return img

            if divcard["ArtFile"]:
                file_path = (
                    divcard["ArtFile"].replace("Art/", "Art/Textures/Interface/2D/DivinationCards/")
                    + ".dds"
                )
                file_name = base_item_type["Name"] + " card art.dds"
                img = os.path.join(self._img_path, file_name)
                try:
                    self._write_dds(
                        data=self.file_system.get_file(file_path),
                        out_path=img,
                        parsed_args=parsed_args,
                        process=process,
                    )
                except FileNotFoundError:
                    console(
                        f"Divination card art file '{file_path}' could not be found",
                        msg=Msg.warning,
                    )
        return True

    _type_divination_card = poe1_component(
        "DivinationCardArt.dat64",
        columns=(
            Column(
                "Effects",
                "card_effects",
                lambda v: "-".join(effect.name_lower for effect in v),
                when=bool,
            ),
        ),
        extra=_divination_card_extra,
        missing="warn",
    )

    """
    This defines the expected data elements for an item class.
    """
    _cls_map = {
        **dict.fromkeys(
            ("Amulet", "AtlasRegionUpgradeItem", "MetamorphosisDNA", "HeistBlueprint", "Trinket"),
            (),
        ),
        **dict.fromkeys(
            ("Armour", "Gloves", "Boots", "Body Armour", "Helmet"),
            (_type_level, _type_attribute, _type_armour),
        ),
        "Shield": (_type_level, _type_attribute, _type_armour, _type_shield),
        **dict.fromkeys(
            (
                "Claw",
                "Dagger",
                "Rune Dagger",
                "Wand",
                "One Hand Sword",
                "Thrusting One Hand Sword",
                "One Hand Axe",
                "One Hand Mace",
                "Sceptre",
                "Bow",
                "Staff",
                "Two Hand Sword",
                "Two Hand Axe",
                "Two Hand Mace",
                "Warstaff",
                "FishingRod",
            ),
            (_type_level, _type_attribute, _type_weapon),
        ),
        **dict.fromkeys(
            ("LifeFlask", "ManaFlask", "HybridFlask", "UtilityFlask"),
            (_type_level, _type_flask, _type_flask_charges),
        ),
        "Active Skill Gem": (_type_gem,),
        "Support Skill Gem": (_type_gem,),
        **dict.fromkeys(
            (
                "Currency",
                "DelveSocketableCurrency",
                "DelveStackableSocketableCurrency",
                "IncubatorStackable",
                "Breachstone",
                "InstanceLocalItem",
                "Gold",
                "BrequelFruit",
            ),
            (_type_currency,),
        ),
        "StackableCurrency": (_type_currency, _type_essence, _type_blight_item, _tattoo),
        "HideoutDoodad": (_type_currency, _type_hideout_doodad),
        "Microtransaction": (_type_currency, _type_microtransaction),
        "DivinationCard": (_type_currency, _type_divination_card),
        "HarvestSeed": (_type_currency, _type_harvest_seed),
        "HarvestPlantBooster": (_type_currency, _type_harvest_plant_booster),
        "LabyrinthTrinket": (_type_labyrinth_trinket,),
        "MapFragment": (_type_currency, _type_map_fragment),
        "QuestItem": (_type_quest_item, _type_heist_contract),
        "HeistContract": (_type_heist_contract,),
        **dict.fromkeys(
            (
                "HeistEquipmentWeapon",
                "HeistEquipmentTool",
                "HeistEquipmentUtility",
                "HeistEquipmentReward",
            ),
            (_type_heist_equipment,),
        ),
        "HeistObjective": (_type_heist_objective,),
        "ItemisedCorpse": (_type_corpse,),
        "NecropolisPack": (_allflame_ember,),
        "Tincture": (_type_level, _type_tincture),
        "SentinelDrone": (_type_sentinel,),
        "BrequelGraft": (_type_graft,),
    }

    def _conflict_active_skill_gems(self, infobox, base_item_type, rr, language):
        return

    def _conflict_quest_items(self, infobox, base_item_type, rr, language):
        qid = game_id(base_item_type).replace("Metadata/Items/QuestItems/", "")
        match = re.match(r"(?:SkillBooks|Act[0-9]+)/Book-(?P<id>.*)", qid)
        if match:
            qid = match.group("id")
            ver = re.findall(r"v[0-9]$", qid)
            # Only need one of the skill books from "choice" quests
            if ver:
                if ver[0] != "v0":
                    return
                qid = qid.replace(ver[0], "")

            try:
                return base_item_type["Name"] + " (%s)" % rr["Quest.dat64"].index["Id"][qid]["Name"]
            except KeyError:
                console("Quest %s not found" % qid, msg=Msg.warning)
        else:
            # Descent skill books
            match = re.match(r"SkillBooks/Descent2_(?P<id>[0-9]+)", qid)
            if match:
                return base_item_type["Name"] + " (%s %s)" % (
                    self._LANG[language]["descent"],
                    match.group("id"),
                )
            else:
                # Bandit respec
                match = re.match(r"SkillBooks/BanditRespec(?P<id>.+)", qid)
                if match:
                    return base_item_type["Name"] + " (%s)" % match.group("id")
                else:
                    match = re.match(
                        r"Metadata/Items/QuestItems/Act7/Firefly(?P<id>[0-9]+)$",
                        game_id(base_item_type),
                    )
                    if match:
                        pageid = "%s (%s)" % (
                            base_item_type["Name"],
                            self._LANG[language]["of"] % (match.group("id"), 7),
                        )
                        infobox["inventory_icon"] = pageid
                        return pageid

        return

    def _conflict_hideout_doodad(self, infobox, base_item_type, rr, language):
        try:
            ho = rr["HideoutDoodads.dat64"].index["BaseItemTypesKey"][base_item_type.rowid]
        except KeyError:
            return

        # This is not perfect, but works currently.
        if ho["HideoutNPCsKey"]:
            if game_id(base_item_type).startswith("Metadata/Items/Hideout/HideoutWounded"):
                name_fmt = self._LANG[self._language]["decoration_wounded"]
            else:
                name_fmt = self._LANG[self._language]["decoration"]
            name = name_fmt % (
                base_item_type["Name"],
                ho["HideoutNPCsKey"]["Hideout_NPCsKey"]["ShortName"],
                ho["MasterLevel"],
            )
            infobox["inventory_icon"] = name
            return name
        elif game_id(base_item_type).startswith("Metadata/Items/Hideout/HideoutTotemPole"):
            # Ingore the test doodads on purpose
            if game_id(base_item_type).endswith("Test"):
                return

            return base_item_type["Name"]

    def _conflict_map_fragments(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_divination_card(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_labyrinth_map_item(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_misc_map_item(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_delve_socketable_currency(self, infobox, base_item_type, rr, language):
        return

    def _conflict_delve_stackable_socketable_currency(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_atlas_region_upgrade(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_incubator(self, infobox, base_item_type, rr, language):
        return

    def _conflict_incubator_stackable(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_breachstone(self, infobox, base_item_type, rr, language):
        return base_item_type["Name"]

    def _conflict_tincture(self, infobox, base_item_type, rr, language):
        if base_item_type.rowid in rr["Tinctures.dat64"].index["BaseItem"]:
            return base_item_type["Name"]

    _conflict_resolver_map = {
        "Active Skill Gem": _conflict_active_skill_gems,
        "QuestItem": _conflict_quest_items,
        # TODO: Make a new doodad resolver that doesn't rely on 'HideoutNPCsKey'
        # 'HideoutDoodad': _conflict_hideout_doodad,
        "MapFragment": _conflict_map_fragments,
        "DivinationCard": _conflict_divination_card,
        "LabyrinthMapItem": _conflict_labyrinth_map_item,
        "MiscMapItem": _conflict_misc_map_item,
        "DelveSocketableCurrency": _conflict_delve_socketable_currency,
        "DelveStackableSocketableCurrency": _conflict_delve_stackable_socketable_currency,
        "AtlasRegionUpgradeItem": _conflict_atlas_region_upgrade,
        "Incubator": _conflict_incubator,
        "IncubatorStackable": _conflict_incubator_stackable,
        "Breachstone": _conflict_breachstone,
        "Tincture": _conflict_tincture,
    }

    def _process_purchase_costs(self, source, infobox):
        for rarity in constants.RARITY:
            if rarity.id >= 5:
                break
            # for i, (item, cost) in enumerate(
            #         source[rarity.name_lower.title() + 'Purchase'],
            #         start=1):
            #     prefix = 'purchase_cost_%s%s' % (rarity.name_lower, i)
            #     infobox[prefix + '_name'] = item['Name']
            #     infobox[prefix + '_amount'] = cost

    def _process_base_item_type(self, base_item_type, infobox):
        m_id = game_id(base_item_type)

        infobox["rarity_id"] = "normal"

        # BaseItemTypes.dat
        infobox["name"] = base_item_type["Name"]
        infobox["class_id"] = game_id(base_item_type["ItemClassesKey"])
        infobox["size_x"] = base_item_type["Width"]
        infobox["size_y"] = base_item_type["Height"]
        if base_item_type["FlavourTextKey"]:
            infobox["flavour_text"] = "<br>".join(
                self._format_description_tags(base_item_type["FlavourTextKey"]["Text"]).splitlines()
            )

        if game_id(base_item_type["ItemClassesKey"]) not in self._IGNORE_DROP_LEVEL_CLASSES:
            infobox["drop_level"] = base_item_type["DropLevel"]

        base_ot = ITFile(parent_or_file_system=self.file_system)
        base_ot.read(self.file_system.get_file(base_item_type["InheritsFrom"] + ".it"))
        try:
            ot = self.it[m_id + ".it"]
        except FileNotFoundError:
            # If we couldn't find an ot for the specific item, use the base ot.
            ot = base_ot
        else:
            # If we did find an ot for the specific item, use it and add things from the base to it.
            ot.merge(base_ot)

        if "enable_rarity" in ot["Mods"]:
            infobox["drop_rarities_ids"] = ", ".join(ot["Mods"]["enable_rarity"])

        tags = [game_id(t) for t in base_item_type["TagsKeys"]]
        infobox["tags"] = ", ".join(tags + list(ot["Base"]["tag"]))
        infobox["metadata_id"] = m_id

        description = ot["Stack"].get("function_text")
        if description:
            infobox["description"] = self.rr["ClientStrings.dat64"].index["Id"][description]["Text"]

        help_text = ot["Base"].get("description_text")
        if help_text:
            infobox["help_text"] = parser.process_keywords(
                "<br>".join(
                    self.rr["ClientStrings.dat64"].index["Id"][help_text]["Text"].splitlines()
                )
            )

        for i, mod in enumerate(base_item_type["Implicit_ModsKeys"]):
            infobox["implicit%s" % (i + 1)] = game_id(mod)

        for i, mod in enumerate(base_item_type["TalismanEnchants"]):
            infobox["enchantment%s" % (i + 1)] = game_id(mod)

    def _export(self, parsed_args: Namespace, items: Sequence[Row], /) -> ExporterResult:
        self.parsed_args = parsed_args
        console("Found %s items. Removing disabled items..." % len(items))
        items = [
            base_item_type for base_item_type in items if not self._in_skip_list(base_item_type)
        ]
        console("%s items left for processing." % len(items))

        console("Loading additional files - this may take a while...")
        self._image_init(parsed_args)
        # Some gems require overlay images to be added to their inventory icons
        self._make_gem_overlays(parsed_args)

        r = ExporterResult()
        self.rr["BaseItemTypes.dat64"].ensure_index("Name")

        if self._language != "English" and parsed_args.english_file_link:
            self._english_reader()["BaseItemTypes.dat64"].ensure_index("Name")

        console("Processing item information...")
        self.num_processed = 0

        for base_item_type in items:
            cls_id = game_id(base_item_type["ItemClassesKey"])
            m_id = game_id(base_item_type)

            self._print_item_rowid(len(items), base_item_type)

            base_fields = OrderedDict()
            self._process_base_item_type(base_item_type, base_fields)
            self._process_purchase_costs(base_item_type, base_fields)

            components = self._cls_map.get(cls_id, ())
            for infobox in self._item_variants(base_fields, base_item_type, components):
                # handle items with duplicate name entries
                page = self._process_name_conflicts(infobox, base_item_type, self._language)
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

                # putting this last since it's usually manually added
                if m_id in self._DROP_DISABLED_ITEMS_BY_ID:
                    infobox["drop_enabled"] = False

                inventory_icon = infobox.get("inventory_icon") or page
                if ":" in inventory_icon:
                    infobox["inventory_icon"] = inventory_icon.replace(":", "")

                cond = ItemWikiCondition(
                    data=infobox,
                    cmdargs=parsed_args,
                )

                wiki_page = [
                    {
                        "page": page,
                        "condition": cond,
                    }
                ]

                if infobox.get("cosmetic_type", None) == "Armour Skin" and "Armour" not in page:
                    wiki_page.append(
                        {
                            "page": page + " Armour",
                            "condition": cond,
                        }
                    )

                ddsfile = base_item_type["ItemVisualIdentityKey"]["DDSFile"]
                if ddsfile and ddsfile in self._PLACEHOLDER_IMAGES:
                    warnings.warn(
                        'Item "%s" has placeholder icon art. Skipping.' % base_item_type["Name"]
                    )
                    continue

                r.add_result(
                    text=cond,
                    out_file="item_%s.txt" % page,
                    wiki_page=wiki_page,
                    wiki_message="Item exporter",
                )

                if parsed_args.store_images:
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

        return r

    def _make_gem_overlays(self, parsed_args: BuilderOptions) -> None:
        if not parsed_args.store_images:
            return

        def process(img: PILImage) -> PILImage:
            img = img.crop((0, 0, 78, 78))
            return img

        for _k, file_path in self._GEM_OVERLAY_MAP.items():
            file_name = posixpath.basename(file_path)
            ico = os.path.join(self._img_path, file_name)
            self._write_dds(
                data=self.file_system.get_file(file_path),
                out_path=ico,
                parsed_args=parsed_args,
                process=process,
            )

    _resize_icon = _resize_item_icon

    def _get_icon_process(
        self, infobox: MutableMapping[str, object], base_item_type: Row
    ) -> Callable[[PILImage], PILImage] | None:
        comp = base_item_type["ItemVisualIdentityKey"]["Composition"]
        if comp == constants.ITEM_VISUAL_COMPOSITIONS.FLASK:

            def flask_icon_process(img: PILImage) -> PILImage:
                return self._resize_icon(flask_icon(img, 78, 156))

            return flask_icon_process
        if game_id(base_item_type["ItemClassesKey"]) in ("Active Skill Gem", "Support Skill Gem"):
            return self._get_gem_icon_process(infobox, comp)
        return self._resize_icon

    def _get_gem_icon_process(
        self, infobox: MutableMapping[str, object], comp: int
    ) -> Callable[[PILImage], PILImage] | None:
        attr = infobox.pop("primary_attribute", None)
        style = infobox.pop("gem_style", None)
        if not isinstance(attr, GemAttribute) or not isinstance(style, int):
            return None

        def shade(base: PILImage, style: int) -> PILImage:
            const = SHADE_LUT[(attr.abbr_lower, style)]
            return _shade_gem(base, const)

        def overlay(base: PILImage, style: int) -> PILImage:
            file_name = posixpath.basename(self._GEM_OVERLAY_MAP[style]).replace(".dds", ".png")
            ico = os.path.join(self._img_path, file_name)
            overlay_img = Image.open(ico)
            base = Image.alpha_composite(overlay_img, base)
            return base

        def process(img: PILImage) -> PILImage:
            if comp == constants.ITEM_VISUAL_COMPOSITIONS.GEM:
                base = img.crop((2 * 78, 0, 3 * 78, 78))
                if style in (
                    constants.GEM_STYLES.TRANSFIGURED_X,
                    constants.GEM_STYLES.TRANSFIGURED_Y,
                ):
                    base = shade(base, style)
                adorn = img.crop((0, 0, 78, 78))
                ico = Image.alpha_composite(base, adorn)
            else:
                ico = img.crop((0, 0, 78, 78))
            if style in (constants.GEM_STYLES.TRARTHAN, constants.GEM_STYLES.EXCEPTIONAL):
                ico = overlay(ico, style)
            ico = self._resize_icon(ico)
            return ico

        return process
