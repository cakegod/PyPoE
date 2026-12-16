"""Build PoE2Wiki item infoboxes from PoE 2 records."""

import math
import os
import warnings
from collections import Counter, OrderedDict, defaultdict
from collections.abc import Mapping
from functools import cached_property

from PIL.Image import Image

from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.common import ParserError
from PyPoE.game.formats.dat import DatRecord, RelationalReader
from PyPoE.game.formats.it import ITFile
from PyPoE.game.formats.translations import collect_partial_inputs
from PyPoE.game.storage.filesystem import MissingBundleError
from PyPoE.support.diagnostics import Msg, console
from PyPoE.support.names import exact_names, id_words
from PyPoE.wiki import item_fields
from PyPoE.wiki.columns import Column, positive, present
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import _resize_icon as _resize_item_icon
from PyPoE.wiki.images import _shade_sigil as _shade_map_sigil
from PyPoE.wiki.images import flask_icon
from PyPoE.wiki.items import ItemBuilder, poe2_component
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.gems.infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    UNCUT_GEM_CLASSES,
    compact_gem,
    gem_name,
)
from PyPoE.wiki.poe2.gems.source import renders_gem_style
from PyPoE.wiki.poe2.item_constants import (
    DRAFT_SUFFIXES,
    DROP_LEVEL_BY_ID,
    EXCLUSIONS,
    IGNORE_DROP_LEVEL_CLASSES,
    INHERENT_SKILL_FIXED_LEVELS,
    INHERENT_SKILL_LEVEL_CLASSES,
    INHERENT_SKILL_MAX_LEVEL,
    LANG,
    REQUIRED_LEVEL_BY_ID,
    TITLES,
    WEAPON_CLASSES,
)
from PyPoE.wiki.poe2.item_infobox import format_item_infobox
from PyPoE.wiki.poe2.numeric import OMITTED_ZERO
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.poe2.skills import SectionEvidence, SkillParserShared


def _visible_items(items, exclusions, *, exclude_gems: bool, inventory: bool = False):
    for item in items:
        name = item["Name"]
        if "[DNT" in name or "[UNUSED" in name:
            continue
        class_id = game_id(item["ItemClass"])
        if exclude_gems and class_id in GEM_ITEM_CLASSES:
            continue
        if not inventory and exclusions.matches(game_id(item), class_id):
            continue
        if (
            class_id not in GEM_CLASSES
            and not inventory
            and name.startswith(("Runemastered", "Runeforged"))
        ):
            continue
        yield item


def item_implicit_mods(rr: RelationalReader) -> list[DatRecord]:
    """Unique modifier rows referenced by exportable, non-gem base items."""
    rows = {}
    for item in _visible_items(rr["BaseItemTypes.dat64"], EXCLUSIONS, exclude_gems=True):
        if not item["Name"]:
            continue
        for mod in item["Implicit_Mods"]:
            if not isinstance(mod, DatRecord):
                raise ValueError(f"{game_id(item)}: unresolved implicit modifier")
            rows[mod.rowid] = mod
    return [rows[key] for key in sorted(rows)]


def item_choices(rr: RelationalReader, language: str) -> dict[str, DatRecord]:
    """Map each editor-facing choice to one base item, independent of wiki page names."""
    groups = defaultdict(list)
    quests = None
    for item in _visible_items(rr["BaseItemTypes.dat64"], EXCLUSIONS, exclude_gems=True):
        name, kind = item["Name"], game_id(item["ItemClass"])
        if not name or kind.endswith("_OLD"):
            continue
        if kind == "QuestItem":
            # The quest component cannot render a row without this join.
            if quests is None:
                try:
                    table = rr["QuestItems.dat64"]
                    table.ensure_index("BaseItemType")
                    quests = table.index["BaseItemType"]
                except FileNotFoundError:
                    quests = {}
            if item.rowid not in quests:
                continue
        groups[name].append(item)

    choices = {}
    suffixes = {**DRAFT_SUFFIXES, **TITLES.suffixes.get(language, {})}
    for name, items in groups.items():
        if len(items) == 1:
            choices[name] = items[0]
            continue
        kinds = Counter(game_id(item["ItemClass"]) for item in items)
        levels = Counter(item["DropLevel"] for item in items)
        for item in items:
            key, kind, level = game_id(item), game_id(item["ItemClass"]), item["DropLevel"]
            suffix = suffixes.get(key)
            if suffix is not None:
                label = name + (suffix or " (Normal)")
            elif kind == "QuestItem" and kinds[kind] == 1:
                label = f"{name} (Quest Item)"
            elif levels[level] == 1:
                label = f"{name} (drop level {level})"
            else:
                label = f"{name} ({id_words(kind if kinds[kind] == 1 else key)})"
            if label in choices or label in groups:
                label = f"{name} ({key})"
            choices[label] = item
    return choices


class WikiCondition(parser.WikiCondition):
    NAME = "Item"
    INDENT = 0


class ItemWikiCondition(WikiCondition):
    NAME = "Item"

    def _get_text(self, data: Mapping[str, object]) -> str:
        if self.cmdargs.format == "template":
            return format_item_infobox(data)
        return super()._get_text(data)


class ItemsParser(ItemBuilder[ExporterResult], SkillParserShared):
    _CLASS_KEY = "ItemClass"

    # Item inventory icons are scaled down so that this is the largest dimension
    _ICON_MAX_DIMENSION = 420

    _titles = TITLES
    _exclusions = EXCLUSIONS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._parsed_args = None
        self._base_it_by_inherits: dict[str, ITFile] = {}
        # Keep gems out of bulk runs, but allow an explicitly requested gem's Item template.
        if getattr(kwargs.get("parsed_args"), "include_gems", False):
            self._exclusions = self._exclusions.allowing(GEM_CLASSES)

    def _item_columns(self, row, columns):
        if self.page_issues is None:
            return super()._item_columns(row, columns)
        # The template deliberately omits zeros. Keep their source evidence
        # separate so an absent column or an unmatched join can never clear data.
        usable = []
        for column in columns:
            key = column.target
            if key in OMITTED_ZERO or key == "spirit":
                try:
                    value = row[column.source]
                except KeyError:
                    names = row.keys()
                    if column.source in names:
                        raise
                    value = None
                if isinstance(value, bool) or not isinstance(value, int | float):
                    if key in {"spirit", "crafting_mod_level_min", "crafting_item_level_max"}:
                        self.page_issues.append(f"Missing client value for {key}")
                    continue
                if self._source_numbers.setdefault(key, value) != value:
                    self.page_issues.append(f"Conflicting client values for {key}")
            usable.append(column)
        return super()._item_columns(row, tuple(usable))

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
        if "[DNT" in name or not renders_gem_style(skill_gem, gem_type):
            return False
        if skill_gem["IsVaalVariant"]:
            infobox["is_vaal_skill_gem"] = True
        if skill_gem["VaalVariant_BaseItemType"]:
            infobox["vaal_variant_id"] = game_id(skill_gem["VaalVariant_BaseItemType"])
        infobox["name"] = gem_name(name or base_item_type["Name"])
        if name:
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

                # Untiered supports can have an explicit unlock level, like lineage gems.
                if support_gem["IsLineage"] or (
                    not skill_gem["CraftingLevel"] and skill_gem["MinLevelReq"] > 1
                ):
                    infobox["required_level"] = skill_gem["MinLevelReq"]
                else:
                    infobox.pop("required_level", None)
                    infobox.pop("drop_level", None)

            if gem_type["SupportText"]:
                infobox["gem_description"] = parser.process_keywords(gem_type["SupportText"])

        primary = OrderedDict()
        evidence = SectionEvidence()
        with collect_partial_inputs() as missing:
            self._skill(
                gra_eff=ge,
                infobox=primary,
                parsed_args=self._parsed_args,
                msg_name=base_item_type["Name"],
                max_level=max_level,
                skill_gem=skill_gem,
                gem_effect=gem_type,
                evidence=evidence,
            )
        evidence.partial_inputs = missing
        sources = getattr(self._parsed_args, "section_sources", None)
        if sources is not None:
            sources[game_id(gem_type)] = evidence

        for k, v in primary.items():
            infobox[k] = v

        return True

    def _type_inherent_skill(self, infobox, base_item_type):
        by_item = self._index_for("ItemInherentSkills.dat64", "BaseItemType")
        skills = {}
        for item in by_item.get(base_item_type.rowid, ()):
            for skill in item["SkillsGranted"]:
                effect = skill["GemEffects"][0]["GrantedEffect"]
                skills[game_id(effect)] = effect

        class_id = game_id(base_item_type["ItemClass"])
        if self._character_skills:
            for mod in base_item_type["Implicit_Mods"]:
                for row in self._character_skills.get(mod, ()):
                    # Conditional off-hand grants don't apply to every item.
                    if not row["Flag0"]:
                        effect = row["SkillGem"]["GemEffects"][0]["GrantedEffect"]
                        skills[game_id(effect)] = effect
        elif class_id == "Spear":
            skills.setdefault("SpearThrowPlayer", None)

        for number, (skill_id, effect) in enumerate(skills.items(), 1):
            prefix = f"inherent_skill{number}_"
            infobox[prefix + "id"] = skill_id
            if skill_id in INHERENT_SKILL_FIXED_LEVELS:
                infobox[prefix + "min_level"] = 0
                infobox[prefix + "max_level"] = 0
            elif class_id in INHERENT_SKILL_LEVEL_CLASSES:
                levels = self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
                maximum = max((row["Level"] for row in levels.get(effect, ())), default=0)
                if maximum > 1:
                    # The wiki derives the minimum from the item's required level.
                    infobox[prefix + "max_level"] = min(maximum, INHERENT_SKILL_MAX_LEVEL)
        return True

    def _item_issue(self, reason: str) -> None:
        if self.page_issues is None:
            raise ValueError(reason)
        self.page_issues.append(reason)

    def _type_level(self, infobox, base_item_type):
        level = base_item_type["DropLevel"]
        required = REQUIRED_LEVEL_BY_ID.get(game_id(base_item_type), level)
        if required != level:
            self._item_issue(
                f"Required level {required} is a manual exception to client drop level {level}"
            )
            # Neither the disputed override nor DropLevel proves a requirement.
            return True
        infobox["required_level"] = required
        return True

    _type_attribute = poe2_component(
        "AttributeRequirements.dat64",
        columns=item_fields.ATTRIBUTES,
        missing="warn",
    )

    _type_armour = poe2_component(
        "ArmourTypes.dat64",
        columns=(
            *item_fields.defences(split_bounds=False),
            Column(
                "IncreasedMovementSpeed",
                "movement_speed",
                lambda v: f"{v / 100:n}",
                when=lambda v: v != 0,
            ),
        ),
    )

    _type_shield = poe2_component("ShieldTypes.dat64", columns=item_fields.SHIELD)

    def _apply_flask_buffs(self, infobox, base_item_type, flasks):
        buffs = flasks["UtilityBuff"]
        if not buffs:
            return

        parts = []
        for buff in buffs:
            # Each buff owns its values, even when two buffs use the same stat.
            definition = buff["BuffDefinition"]
            flags = definition["GrantedFlags"]
            stats = [game_id(stat) for stat in (*definition["StatsKeys"], *flags)]
            values = buff["StatValues"] + [1] * len(flags)
            if len(stats) != len(values):
                raise ValueError("Flask buff stats and values have different lengths")
            lines = self._get_stats(stats, values, translation_file="stat_descriptions.csd")
            if text := parser.process_keywords(self._format_lines(lines)):
                parts.append(text)
        infobox["buff_stat_text"] = "<br>".join(parts)

    _type_flask = poe2_component(
        "Flasks.dat64",
        columns=item_fields.flask("BuffDefinition"),
        extra=_apply_flask_buffs,
    )

    _type_flask_charges = poe2_component(
        "ComponentCharges.dat64",
        key="BaseItemTypesKey",
        source="Id",
        columns=item_fields.CHARGES,
    )

    _type_weapon = poe2_component(
        "WeaponTypes.dat64",
        columns=(
            *item_fields.WEAPON,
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
        for key in ("description", "help_text"):
            if infobox.get(key):
                infobox[key] = parser.process_keywords(
                    parser.parse_and_handle_description_tags(rr=self.rr, text=infobox[key])
                )
        action = currency["Action"]
        if action in ("use_liquid_emotion", "use_liquid_emotion_then_fracture"):
            try:
                lines = self._liquid_emotion_outcomes(
                    base_item_type, fractured=action == "use_liquid_emotion_then_fracture"
                )
            except (FileNotFoundError, KeyError, ValueError) as exc:
                self._item_issue(f"Incomplete liquid emotion outcomes: {exc}")
            else:
                intro = infobox.get("description")
                infobox["description"] = (intro + "<br><br>" if intro else "") + "<br>".join(lines)
        return True

    def _liquid_emotion_outcomes(self, item, *, fractured: bool) -> list[str]:
        # Both ordinary and Time-Lost jewels have outcomes. Only the former
        # also have the amulet instilling component in BlightCraftingItems.
        index = self._index_for("LiquidEmotionOutcomes.dat64", "BaseItemType")
        rows = index.get(item, ())
        if len(rows) != 1:
            raise ValueError(f"expected one LiquidEmotionOutcomes row, found {len(rows)}")
        row = rows[0]
        strings = self._index_for("ClientStrings.dat64", "Id")

        def label(key: str) -> str:
            text = strings[key]["Text"]
            if not text:
                raise ValueError(f"empty client string {key}")
            return text

        choices = {
            "LiquidEmotion" + attribute: (row[jewel + "Prefix"], row[jewel + "Suffix"])
            for jewel, attribute in (
                ("Ruby", "Str"),
                ("Sapphire", "Int"),
                ("Emerald", "Dex"),
                ("Diamond", "Diamond"),
            )
        }
        # An absent Diamond outcome is significant even if the other three agree.
        first = choices["LiquidEmotionStr"]
        if all(pair == first for pair in choices.values()):
            choices = {"LiquidEmotionAllGems": first}

        lines = []
        for jewel, pair in choices.items():
            heading = jewel
            for mod in pair:
                if mod is None:
                    continue
                stats = self._get_stats(
                    mod=mod, retained_private=frozenset({"local_jewel_effect_base_radius"})
                )
                text = self._format_lines(stats)
                if not text:
                    raise ValueError(f"no text for {game_id(mod)}")
                radius = mod["RadiusJewelType"]
                if radius in (1, 2):
                    wrapper = label(
                        "ModStatJewelAddToSmall" if radius == 1 else "ModStatJewelAddToNotable"
                    )
                    if "{0}" not in wrapper:
                        raise ValueError("missing radius stat placeholder")
                    text = wrapper.replace("{0}", text)
                elif radius != 3:
                    raise ValueError(f"unknown jewel radius type {radius}")
                # The wiki lists the roll text in plain language. Several
                # internal jewel keywords have no matching wiki article.
                text = parser.strip_keywords(text)
                if fractured:
                    text = "{{c|fractured|" + text + "}}"
                lines.append(f"{label(heading)}: {text}")
                heading = "LiquidEmotionAllGemsEitherMod"
        if not lines:
            raise ValueError("no jewel modifiers")
        return lines

    _type_currency = poe2_component(
        "CurrencyItems.dat64",
        columns=item_fields.currency(),
        extra=_currency_extra,
        missing="warn",
    )

    # Some classes contain both Stack components and unrelated items. Keep
    # any explicit CurrencyItems row, but do not require one for a definition
    # with a known alternative component and no Stack.
    _optional_currency = poe2_component(
        "CurrencyItems.dat64",
        columns=item_fields.currency(),
        extra=_currency_extra,
        missing="ignore",
    )

    _type_tiered_currency = poe2_component(
        "TieredCurrency.dat64",
        columns=(Column("MinimumModLevel", "crafting_mod_level_min", when=bool),),
        missing="ignore",
    )

    def _type_map_extra(self, infobox, base_item_type, waystone):
        try:
            number = waystone["Tier"]
            tier = (
                self._index_for("MapTiers.dat64", "Tier").get(number)
                if type(number) is int
                else None
            )
            level = tier.only()["Level"] if tier else None
        except (KeyError, FileNotFoundError):
            level = None
        if type(level) is int and level >= 0:
            infobox["map_area_level"] = level
        elif self.page_issues is not None:
            self.page_issues.append("Missing or ambiguous map area level")
        return True

    _type_map = poe2_component(
        "Maps.dat64",
        columns=(Column("Tier", "map_tier"),),
        extra=_type_map_extra,
        missing="warn",
    )

    def _type_essence_extra(self, infobox, base_item_type, essence):
        lines = []
        if intro := infobox.get("description"):
            lines.append(intro)
        for mod in self._index_for("EssenceMods.dat64", "Essence").get(essence, ()):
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

            text = parser.process_keywords(desc or "")
            if line := ": ".join(filter(None, (target, text))):
                lines.append(line)

        if lines:
            infobox["description"] = "<br>".join(lines)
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

        # Group translated lines by destination, keeping client order within each group.
        ordinary, bonded = [], []
        for row in self._index_for("SoulCoreStats.dat64", "SoulCore")[soulcore]:
            category = row["StatCategory"]
            target = category["Display"] or category["TargetItemClasses"][0]["Name"]
            for field, lines in (("Stats", ordinary), ("BondedStats", bonded)):
                if not row[field]:
                    continue
                stats = [game_id(stat) for stat in row[field]]
                text = self._get_stats(
                    stats, row[field + "Values"], translation_file="stat_descriptions.csd"
                )
                if text:
                    lines.append(f"{target}: {'<br>'.join(text)}")

        if ordinary:
            infobox["augment_stat_text"] = parser.process_keywords("<br>".join(ordinary))
        if bonded:
            infobox["augment_stat_text_bonded"] = parser.process_keywords("<br>".join(bonded))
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
        **dict.fromkeys(
            ("Shield", "Buckler", "TowerShield", "Targe", "CrestShield"),
            (_type_inherent_skill, _type_level, _type_attribute, _type_armour, _type_shield),
        ),
        **dict.fromkeys(
            WEAPON_CLASSES,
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
        **dict.fromkeys(UNCUT_GEM_CLASSES, (_type_uncutgem,)),
        **dict.fromkeys(
            (
                "Currency",
                "Omen",
                "IncubatorStackable",
                "BrequelFruit",
                "DivinationCard",
                "MapFragment",
                "AtlasCurrency",
                "Expedition2Logbooks",
                "PinnacleKeyStackable",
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
                LANG[language]["of"] % (qid, 4),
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
        cache = self._base_it_by_inherits
        if inherits in cache:
            return cache[inherits]

        base = ITFile(parent_or_file_system=self.file_system)
        base.read(self.file_system.get_file(inherits + ".it"))
        cache[inherits] = base
        return base

    def _definition(self, name: str, *, inherited: bool) -> ITFile | None:
        """Only the item-specific file itself is optional, not its dependencies."""
        try:
            if inherited:
                return self._load_base_it(name)
            try:
                raw = self.file_system.get_file(name + ".it")
            except FileNotFoundError:
                return None
            definition = ITFile(parent_or_file_system=self.file_system)
            definition.read(raw)
            return definition
        except MissingBundleError:
            raise
        except (OSError, KeyError, ParserError, UnicodeError) as exc:
            if self.page_issues is None:
                raise
            self.page_issues.append(f"Incomplete item definition {name}.it: {exc}")
            return None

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

        if class_id not in IGNORE_DROP_LEVEL_CLASSES:
            level = base_item_type["DropLevel"]
            infobox["drop_level"] = level
            if m_id in DROP_LEVEL_BY_ID and DROP_LEVEL_BY_ID[m_id] != level:
                self._item_issue(
                    f"Client drop level {level} conflicts with manual value {DROP_LEVEL_BY_ID[m_id]}"
                )

        base = self._definition(base_item_type["InheritsFrom"], inherited=True)
        ot = self._definition(m_id, inherited=False)
        if ot is None:
            ot = base
        elif base is not None:
            ot.merge(base)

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

        # Existence in Mods is not evidence that a specific belt rolls that tier.
        # Do not silently add a charm roll or remove a wiki-maintained one.
        implicits = [game_id(mod) for mod in base_item_type["Implicit_Mods"]]
        if class_id == "Belt" and not any(
            i.startswith("BeltImplicitCharmSlots") for i in implicits
        ):
            self._item_issue("No explicit charm-slot implicit on this belt in BaseItemTypes")
        for i, mod in enumerate(implicits, 1):
            infobox[f"implicit{i}"] = mod
        return ot

    @cached_property
    def _choices(self):
        return item_choices(self.rr, self.lang)

    @cached_property
    def _draft_names(self):
        return {game_id(row): label for label, row in self._choices.items()}

    def by_name(self, parsed_args):
        choices = self._choices
        names = exact_names(
            parsed_args.name,
            set(choices),
            "Find base items with pypoe item find TEXT. For gems use pypoe gem export NAME.",
        )
        return self.export(parsed_args, [choices[name] for name in names])

    def export(self, parsed_args, items):
        self._parsed_args = parsed_args
        gem_inventory = getattr(parsed_args, "gem_inventory", False)
        items = list(
            _visible_items(
                items,
                self._exclusions,
                exclude_gems=getattr(parsed_args, "exclude_gems", False),
                inventory=gem_inventory,
            )
        )
        self._image_init(parsed_args)

        pages = ExporterResult()
        self.num_processed = 0

        for base_item_type in items:
            name = base_item_type["Name"]
            cls_id = game_id(base_item_type["ItemClass"])
            # The gem inventory includes every uncut level, even without a SkillGems row.
            # Local bulk item exports keep their ordinary, consolidated uncut pages.
            gem = cls_id in GEM_CLASSES or (gem_inventory and cls_id in UNCUT_GEM_CLASSES)
            if gem and parsed_args.format != "template":
                raise ValueError(
                    "PoE 2 gems export only as compact Item wikitext; omit --format lua"
                )
            m_id = game_id(base_item_type)
            if not name:
                pages.skipped.append((m_id, "The client has no item name"))
                console(
                    f'ITEM_SKIP id="{m_id}" class="{cls_id}": empty item name',
                    msg=Msg.warning,
                )
                continue

            if not gem_inventory or getattr(parsed_args, "debug", False):
                self._print_item_rowid(len(items), base_item_type)

            base_fields = OrderedDict()
            self.page_issues = []
            self._source_numbers: dict[str, int | float] = {}
            try:
                definition = self._process_base_item_type(base_item_type, base_fields)
            except MissingBundleError as exc:
                raise MissingBundleError(f'Cannot export "{name}": {exc}') from exc

            components = self._cls_map.get(cls_id, ())
            alternative = {
                "InstanceLocalItem": "Quest",
                "BrequelFruit": "BrequelFruit",
                "Currency": "Usable",
            }.get(cls_id)
            if (
                alternative
                and definition is not None
                and alternative in definition
                and "Stack" not in definition
                and not self.page_issues
            ):
                components = tuple(
                    type(self)._optional_currency if fn is type(self)._type_currency else fn
                    for fn in components
                )
            if getattr(self.specification, "poe2_patch", None) and cls_id in (
                "Sceptre",
                "Wand",
                "Staff",
            ):
                components = (*components, type(self)._type_attribute)
            variants = self._item_variants(base_fields, base_item_type, components, strict=gem)
            reason = ". ".join(self.page_issues)
            if reason:
                console(f"{name}: {reason}", msg=Msg.warning)
            if not variants:
                reason = reason or f"Missing required {cls_id} data"
                pages.skipped.append((name, f"{reason} for {m_id}"))
            for infobox in variants:
                page = (
                    infobox["name"]
                    if gem_inventory
                    else self._process_name_conflicts(infobox, base_item_type, self.lang)
                )
                # Picker labels distinguish local files, never automatic wiki targets.
                label = page
                if not page and getattr(parsed_args, "exclude_gems", False):
                    label = self._draft_names.get(m_id)
                if not label:
                    pages.skipped.append((name, f"No unambiguous draft name for {m_id}"))
                    continue
                icon_name = self._inventory_icon_name(
                    infobox, base_item_type, cls_id, label, parsed_args
                )

                fields = compact_gem(infobox) if gem else infobox
                pages.add_template(
                    ItemWikiCondition(fields, parsed_args),
                    title=None if gem else page,
                    out_file=f"item_{label}.txt",
                    draft_name=None if page else label,
                    hold=reason,
                    cleared=frozenset(
                        key
                        for key, value in self._source_numbers.items()
                        if value == 0 and key in OMITTED_ZERO and key not in fields
                    ),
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
                        out_path=os.path.join(self._img_path, icon_name + " inventory icon.dds"),
                        parsed_args=parsed_args,
                        process=self._get_icon_process(base_item_type),
                    )

                infobox.pop("gem_style", None)

        return pages

    _resize_icon = _resize_item_icon

    def _get_icon_process(self, base_item_type):
        comp = base_item_type["ItemVisualIdentityKey"]["Composition"]
        if comp == constants.ITEM_VISUAL_COMPOSITIONS.FLASK:

            def flask_icon_process(img: Image):
                return self._resize_icon(flask_icon(img, 105, 212))

            return flask_icon_process
        return self._resize_icon

    _shade_sigil = _shade_map_sigil
