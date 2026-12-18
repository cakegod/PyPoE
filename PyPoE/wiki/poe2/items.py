"""Build PoE2Wiki item infoboxes from PoE 2 records."""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from functools import cached_property
from typing import cast

from PIL.Image import Image

from PyPoE.export.draft import ItemHelp
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.game.formats.translations import collect_partial_inputs
from PyPoE.support.names import checked_local_name, exact_names, id_words
from PyPoE.wiki import item_fields
from PyPoE.wiki.columns import Column, positive, present
from PyPoE.wiki.game_id import GameIdSource, game_id
from PyPoE.wiki.images import _shade_sigil as _shade_map_sigil
from PyPoE.wiki.images import flask_icon, resize_icon
from PyPoE.wiki.items import ItemBuilder, equipment, poe2_component
from PyPoE.wiki.parser_base import mod_slots
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.gems.infobox import (
    GEM_ITEM_CLASSES,
    UNCUT_GEM_CLASSES,
    compact_gem,
    gem_name,
)
from PyPoE.wiki.poe2.gems.source import gem_names
from PyPoE.wiki.poe2.item_constants import (
    DRAFT_SUFFIXES,
    EXCLUSIONS,
    IGNORE_DROP_LEVEL_CLASSES,
    INHERENT_SKILL_FIXED_LEVELS,
    INHERENT_SKILL_LEVEL_CLASSES,
    INHERENT_SKILL_MAX_LEVEL,
    MISSING_ATTRIBUTE_REQUIREMENTS,
    OPTIONAL_OMEN_CURRENCY,
    OPTIONAL_SOULCORE_CURRENCY,
    RULES,
    WEAPON_CLASSES,
)
from PyPoE.wiki.poe2.skills import SectionEvidence, SkillParserShared


def _item_conditions(ids, values):
    # An individual augment or a complete essence mod is neither a gem nor
    # the weapon it can be applied to. Only its own damage override applies.
    for stat, flag in (
        ("local_physical_damage_+%", "local_weapon_no_physical_damage"),
        ("base_number_of_crossbow_bolts", "quality_display_base_number_of_crossbow_bolts_is_gem"),
    ):
        if stat in ids and flag not in ids:
            ids.append(flag)
            values.append(0)


def _soulcore_type_id(value: object) -> object:
    return (
        game_id(cast("GameIdSource", value))
        if isinstance(value, (dict, DatRecord, IndexResult))
        else value
    )


def _soulcore_type_name(value: object) -> object:
    return (
        parser.strip_keywords(cast("str", value["Name"]))
        if isinstance(value, (dict, DatRecord, IndexResult))
        else value
    )


def _base_item_id(row: object) -> str:
    try:
        return game_id(cast("GameIdSource", row))
    except (KeyError, TypeError, AttributeError, ValueError):
        return ""


def _excluded_base(item):
    key, kind = game_id(item), game_id(item["ItemClass"])
    if kind.endswith("_OLD") or EXCLUSIONS.matches(key, kind):
        return True
    if item.get("ModDomain") != constants.MOD_DOMAIN.ITEM:
        return False

    # Verisium equipment is crafted from a base. The last Grasping Mail is
    # a distinct base. Name prefixes and runeforged tags both miss variants.
    if "Verisium" in key:
        return key != "Metadata/Items/Armours/BodyArmours/FourBodyStrDexInt3Verisium9"
    return any(game_id(tag) == "demigods" for tag in item["TagsKeys"] if tag)


def _visible_items(items, *, gems=False):
    """Gem drafts follow the client class and variant rows, independently of base items."""
    for item in items:
        name = item["Name"] or ""
        if "[DNT" in name or "[UNUSED" in name:
            continue
        if gems:
            if game_id(item["ItemClass"]) in GEM_ITEM_CLASSES:
                yield item
        elif not _excluded_base(item):
            yield item


def _quest_join_index(rr):
    if rr is None:
        return None
    try:
        table = rr["QuestItems.dat64"]
        table.ensure_index("BaseItemType")
        return table.index["BaseItemType"]
    except (FileNotFoundError, KeyError, AttributeError, TypeError):
        return {}


def exportable_items(rr, items, *, gems=False):
    """Picker choices that can be rendered without inventing required data.

    The exporter and audit deliberately use :func:`_visible_items` so skipped
    rows cannot disappear from releases or completeness accounting.
    """
    quests = None
    for item in _visible_items(items, gems=gems):
        if not item["Name"]:
            continue
        if not gems and game_id(item["ItemClass"]) == "QuestItem":
            if quests is None:
                quests = _quest_join_index(rr)
            if quests is not None and item.rowid not in quests:
                continue
        yield item


def item_implicit_mods(rr: RelationalReader) -> list[DatRecord]:
    """Unique modifier rows referenced by exportable, non-gem base items."""
    rows = {}
    for item in _visible_items(rr["BaseItemTypes.dat64"]):
        if not item["Name"]:
            continue
        for mod in item["Implicit_Mods"]:
            if not isinstance(mod, DatRecord):
                msg = f"{game_id(item)}: unresolved implicit modifier"
                raise ValueError(msg)
            rows[mod.rowid] = mod
    return [rows[key] for key in sorted(rows)]


def context_names(kind: str, data) -> set[str]:
    """List the same labels for a CLI search or a live browser context."""
    if kind == "gems":
        return gem_names(data.rr)

    choices = item_choices(data.rr, data.language)
    # A generated suffix such as "(drop level 8)" can disguise an otherwise blank name.
    for row in choices.values():
        checked_local_name(row["Name"])
    return set(choices)


def item_choices(rr: RelationalReader, language: str) -> dict[str, DatRecord]:
    """Map each editor-facing choice to one base item, independent of wiki page names."""
    groups = defaultdict(list)
    for item in exportable_items(rr, rr["BaseItemTypes.dat64"]):
        groups[item["Name"]].append(item)

    choices = {}
    for name, items in groups.items():
        if len(items) == 1:
            choices[name] = items[0]
            continue
        kinds = Counter(game_id(item["ItemClass"]) for item in items)
        levels = Counter(item["DropLevel"] for item in items)
        for item in items:
            key, kind, level = game_id(item), game_id(item["ItemClass"]), item["DropLevel"]
            suffix = DRAFT_SUFFIXES.get(key)
            if language == "English" and key in RULES:
                suffix = RULES[key].suffix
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


CURRENCY_CLASSES = (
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
)

OPTIONAL_CURRENCY_SECTIONS = {
    "InstanceLocalItem": "Quest",
    "BrequelFruit": "BrequelFruit",
    "Currency": "Usable",
}


class ItemsParser(ItemBuilder, SkillParserShared):
    _IGNORE_DROP_LEVEL_CLASSES = IGNORE_DROP_LEVEL_CLASSES

    _strict_items = False
    _description = _keywords = staticmethod(parser.process_keywords)
    _rules = RULES
    _in_skip_list = staticmethod(_excluded_base)

    @staticmethod
    def _base_drop_level(row: object) -> int | None:
        if isinstance(row, DatRecord):
            level = row.get("DropLevel")
        elif isinstance(row, IndexResult) and len(row) == 1:
            level = row.only().get("DropLevel")
        elif isinstance(row, Mapping):
            level = row.get("DropLevel")
        else:
            return None
        return level if type(level) is int and level > 0 else None

    def _support_item_level(self, tier) -> int | None:
        """Read a support gem's unlock item level from the uncut-gem tier ladder."""
        try:
            tier = int(tier)
        except (TypeError, ValueError):
            return None
        if tier <= 1:
            return None
        try:
            rows = self._index_for("UncutGemTiers.dat64", "Tier").get(tier, ())
        except (FileNotFoundError, KeyError):
            return None
        for row in rows:
            item_class = row["ItemClass"]
            if item_class is None:
                continue
            try:
                if game_id(item_class) != "UncutSupportGemStackable":
                    continue
            except (KeyError, TypeError):
                continue
            base = row["BaseItemTypes"]
            if type(base) is int:
                try:
                    base = self.rr["BaseItemTypes.dat64"][base]
                except (FileNotFoundError, KeyError, IndexError):
                    continue
            if level := self._base_drop_level(base):
                return level
        return None

    def _gem_effect(self, infobox: dict, base_item_type, skill_gem, gem_type):
        name = gem_type["Name"]
        infobox["name"] = gem_name(name or base_item_type["Name"])
        if name:
            infobox["base_item_id"] = infobox.pop("metadata_id")

        weights = item_fields.gem_weights(skill_gem)
        total = sum(weights.values())
        scale = 100 / total if total else 1
        for attr, weight in weights.items():
            if (percent := math.floor(weight * scale)) > 0:
                infobox[attr + "_percent"] = percent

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

        if ge["IsSupport"]:
            if (item_level := self._support_item_level(skill_gem["CraftingLevel"])) is not None:
                infobox["support_item_level"] = item_level
            support = self._index_for("SupportGems.dat64", "SkillGem").get(skill_gem.rowid)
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

        primary = {}
        evidence = SectionEvidence()
        with collect_partial_inputs() as missing:
            self._skill(
                gra_eff=ge,
                infobox=primary,
                parsed_args=self._parsed_args,
                msg_name=base_item_type["Name"],
                skill_gem=skill_gem,
                gem_effect=gem_type,
                evidence=evidence,
            )
        evidence.partial_inputs = missing
        sources = getattr(self._parsed_args, "section_sources", None)
        if sources is not None:
            sources[game_id(gem_type)] = evidence

        infobox.update(primary)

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
        infobox["required_level"] = base_item_type["DropLevel"]
        return True

    _type_attribute_optional = poe2_component(
        "AttributeRequirements", *item_fields.ATTRIBUTES, missing="ignore"
    )
    _type_attribute_strict = poe2_component(
        "AttributeRequirements", *item_fields.ATTRIBUTES, missing="warn"
    )

    def _type_attribute(self, infobox, base_item_type):
        if _base_item_id(base_item_type) in MISSING_ATTRIBUTE_REQUIREMENTS:
            return self._type_attribute_optional(infobox, base_item_type)
        return self._type_attribute_strict(infobox, base_item_type)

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
                msg = "Flask buff stats and values have different lengths"
                raise ValueError(msg)
            lines = self._get_stats(stats, values, translation_file="stat_descriptions.csd")
            if text := parser.process_keywords(self._format_lines(lines)):
                parts.append(text)
        infobox["buff_stat_text"] = "<br>".join(parts)

    _type_spirit = poe2_component(
        "ItemSpirit", Column("SpiritGranted", "spirit", when=present), missing="warn"
    )

    _type_quest_item = poe2_component(
        "QuestItems",
        Column("HelpText", "help_text", lambda v: parser.process_keywords(v["Text"]), when=bool),
        Column(
            "Description",
            "description",
            lambda v: parser.process_keywords(v["Text"]),
            when=bool,
        ),
    )

    _type_forgemark = poe2_component(
        "ConquerorsCurrencyTypes",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        missing="warn",
    )

    def _currency_extra(self, infobox, base_item_type, currency):
        for key in ("description", "help_text"):
            if infobox.get(key):
                infobox[key] = parser.process_keywords(
                    parser.parse_and_handle_description_tags(rr=self.rr, text=infobox[key])
                )
        # The client displays this separately from CurrencyItems.Directions.
        # Keep the wiki's choice of whether to include it in the tooltip.
        if infobox.get("help_text") and (currency["StackSize"] or 0) > 1:
            try:
                strings = self._index_for("ClientStrings.dat64", "Id")
                hint = strings.get("ItemDisplayStackDescription")
                text = hint["Text"] if hint is not None else ""
            except (FileNotFoundError, KeyError, AttributeError, TypeError):
                pass
            else:
                if text:
                    self._item_help = ItemHelp(expanded=infobox["help_text"] + " " + text)
        action = currency["Action"]
        if action and action.startswith("conquerors_reforge_"):
            return self._type_forgemark(infobox, base_item_type)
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
            msg = f"expected one LiquidEmotionOutcomes row, found {len(rows)}"
            raise ValueError(msg)
        row = rows[0]
        strings = self._index_for("ClientStrings.dat64", "Id")

        def label(key: str) -> str:
            text = strings[key]["Text"]
            if not text:
                msg = f"empty client string {key}"
                raise ValueError(msg)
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
            for slot, mod in zip(("Prefix", "Suffix"), pair, strict=True):
                if mod is None:
                    continue
                stats = self._get_stats(
                    mod=mod, retained_private=frozenset({"local_jewel_effect_base_radius"})
                )
                text = self._format_lines(stats)
                if not text:
                    msg = f"no text for {game_id(mod)}"
                    raise ValueError(msg)
                radius = mod["RadiusJewelType"]
                if radius in (1, 2):
                    wrapper = label(
                        "ModStatJewelAddToSmall" if radius == 1 else "ModStatJewelAddToNotable"
                    )
                    if "{0}" not in wrapper:
                        msg = "missing radius stat placeholder"
                        raise ValueError(msg)
                    text = wrapper.replace("{0}", text)
                elif radius != 3:
                    msg = f"unknown jewel radius type {radius}"
                    raise ValueError(msg)
                # The wiki lists the roll text in plain language. Several
                # internal jewel keywords have no matching wiki article.
                text = parser.strip_keywords(text)
                if fractured:
                    text = "{{c|fractured|" + text + "}}"
                # Contempt mentions the opposite affix in its effect. Use the
                # outcome slot itself, including when the first slot is empty.
                affix = label("UnifiedCraftingCategory" + slot)
                lines.append(f"{label(heading)} {affix}: {text}")
                heading = "LiquidEmotionAllGemsEitherMod"
        if not lines:
            msg = "no jewel modifiers"
            raise ValueError(msg)
        return lines

    _type_currency = poe2_component(
        "CurrencyItems", *item_fields.currency(), extra=_currency_extra, missing="warn"
    )

    # Some classes contain both Stack components and unrelated items. Keep
    # any explicit CurrencyItems row, but do not require one for a definition
    # with a known alternative component and no Stack.
    _optional_currency = poe2_component(
        "CurrencyItems", *item_fields.currency(), extra=_currency_extra, missing="ignore"
    )

    def _currency_row_exists(self, base_item_type):
        try:
            return bool(
                self._index_for("CurrencyItems.dat64", "BaseItemType").get(base_item_type.rowid)
            )
        except (FileNotFoundError, KeyError):
            return False

    def _type_omen_currency(self, infobox, base_item_type):
        if _base_item_id(
            base_item_type
        ) in OPTIONAL_OMEN_CURRENCY and not self._currency_row_exists(base_item_type):
            return self._optional_currency(infobox, base_item_type)
        return self._type_currency(infobox, base_item_type)

    _type_tiered_currency = poe2_component(
        "TieredCurrency",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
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
        "Maps", Column("Tier", "map_tier"), extra=_type_map_extra, missing="warn"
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
                        effect = mod[mod_key]
                        ids, values = self._read_mod_stats(effect)
                        kind = effect.get("ModType")
                        if kind:
                            linked = [
                                game_id(stat)
                                for _, _, stat, _ in mod_slots(effect, linked_only=True)
                                if stat is not None
                            ]
                            if linked == [game_id(s) for s in kind.get("Stat", ())]:
                                _item_conditions(ids, values)
                        stats = self._get_stats(ids, values, mod=effect)
                        desc = "<br>".join(stats)
                        break

            text = parser.process_keywords(desc or "")
            if line := ": ".join(filter(None, (target, text))):
                lines.append(line)

        if lines:
            infobox["description"] = "<br>".join(lines)
        return True

    _type_essence = poe2_component(
        "Essences",
        Column("MonsterMod", "essence_monster_modifier_ids", game_id, when=bool),
        extra=_type_essence_extra,
        missing="ignore",
    )

    _type_liquid_emotion = poe2_component(
        "BlightCraftingItems",
        Column("Tier", "liquid_emotion_tier"),
        Column("EnchantedMod", "liquid_emotion_mod", game_id, when=bool),
        missing="ignore",
    )

    _type_abyss_bones = poe2_component(
        "AbyssBenchTicketTypes",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        missing="ignore",
    )

    def _augment_lines(self, links, amounts):
        ids = [game_id(stat) for stat in links]
        values = list(amounts)
        if len(ids) != len(values) or len(set(ids)) != len(ids):
            self._item_issue("Augment stat IDs and values have different lengths or duplicate IDs")
            return []
        dictionary = self.tc["stat_descriptions.csd"]
        # A suffix increases both the suffix cap and the overall cap by one.
        # The Fox Idol grants the effect and enables its display. Each paired
        # effect is fully described by the first line only for equal unit flags.
        if (
            values == [1, 1]
            and tuple(ids)
            in {
                ("local_maximum_suffixes_allowed_+", "local_maximum_mods_allowed_+"),
                (
                    "local_non_fox_idols_gain_additional_socketable_mods",
                    "display_additional_socketable_mods_for_idols",
                ),
            }
            and dictionary.describes(ids[0])
            and not dictionary.describes(ids[1])
        ):
            lines = self._get_stats(ids[:1], values[:1], translation_file="stat_descriptions.csd")
            if lines:
                return lines
        # This private Buckler effect has no client prose. Distinguish an
        # editorial description from a visible, localized tooltip.
        if (
            self.lang == "English"
            and ids == ["companions_gain_onslaught_when_you_parry"]
            and values == [1]
            and links[0].get("IsPublic") is False
            and not dictionary.describes(ids[0])
            and not dictionary.suppresses(ids[0])
        ):
            return ["[Companion|Companions] gain [Onslaught] when you [Parry] (Hidden)"]
        _item_conditions(ids, values)
        return self._get_stats(ids, values, translation_file="stat_descriptions.csd")

    def _type_soulcore_extra(self, infobox, base_item_type, soulcore):
        # Ancient Augments carry their directions on SoulCores itself. They
        # have a limit and dedicated effects, but no currency stack record.
        limit = soulcore["Limit"]
        directions = soulcore.get("Description")
        ancient = bool(limit and game_id(limit) == "AncientAugment")
        if ancient:
            if self._currency_row_exists(base_item_type):
                self._type_currency(infobox, base_item_type)
            else:
                self._optional_currency(infobox, base_item_type)
            if directions and directions["Text"]:
                self._item_help = ItemHelp(inherited=infobox.get("help_text", ""))
                infobox["help_text"] = parser.process_keywords(directions["Text"])
        elif _base_item_id(
            base_item_type
        ) in OPTIONAL_SOULCORE_CURRENCY and not self._currency_row_exists(base_item_type):
            self._optional_currency(infobox, base_item_type)
        else:
            self._type_currency(infobox, base_item_type)
        # Some have extra desc that is not in game
        if infobox.get("description"):
            infobox.pop("description")

        # Group translated lines by destination, keeping client order within each group.
        ordinary, bonded = [], []
        targets = self._index_for("SoulCoreStats.dat64", "SoulCore")[soulcore]
        for row in targets:
            category = row["StatCategory"]
            target = category["Display"] or category["TargetItemClasses"][0]["Name"]
            for field, lines in (("Stats", ordinary), ("BondedStats", bonded)):
                if not row[field]:
                    continue
                text = self._augment_lines(row[field], row[field + "Values"])
                if text:
                    lines.append(f"{target}: {'<br>'.join(text)}")

        if self.lang == "English" and len(targets) == 1 and not directions:
            classes = targets[0]["StatCategory"].get("TargetItemClasses")
            help_text = infobox.get("help_text", "")
            if classes and len(classes) == 1 and "in a Weapon or Armour " in help_text:
                # The editor may have named the sole permitted equipment class.
                name = _base_item_id(classes[0])
                if name:
                    lower = name.casefold()
                    phrase = (
                        f"in {name} "
                        if lower.endswith("s")
                        else f"in {'an' if lower[0] in 'aeiou' else 'a'} {name} "
                    )
                    previous = self._item_help
                    expanded = (previous.expanded or help_text).replace(
                        "in a Weapon or Armour ", phrase
                    )
                    self._item_help = ItemHelp(expanded=expanded, inherited=previous.inherited)
        if ordinary:
            infobox["augment_stat_text"] = parser.process_keywords("<br>".join(ordinary))
        if bonded:
            infobox["augment_stat_text_bonded"] = parser.process_keywords("<br>".join(bonded))
        return True

    _type_soulcore = poe2_component(
        "SoulCores",
        Column("RequiredLevel", "required_level", when=positive),
        Column(
            "Limit",
            "augment_limit",
            lambda v: (
                parser.process_keywords(v["Text"].format(v["Limit"])) if v["Text"] else v["Limit"]
            ),
            when=bool,
        ),
        Column("Type", "augment_type_id", _soulcore_type_id, when=bool),
        Column("Type", "augment_type", _soulcore_type_name, when=bool),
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
        else:
            msg = f"Unknown uncut gem class: {class_id}"
            raise ValueError(msg)

        infobox["help_text"] = self.rr["ClientStrings.dat64"].index["Id"][help_text]["Text"]
        infobox["description"] = (
            self.rr["ClientStrings.dat64"].index["Id"][desc_text]["Text"].replace("{0}", "#")
        )

        return True

    _cls_map = {
        **equipment(
            poe2_component,
            armour_class="Focus",
            extra_shields=("Buckler", "TowerShield", "Targe", "CrestShield"),
            buff_key="BuffDefinition",
            defence=(
                *item_fields.defences(split_bounds=False),
                Column(
                    "IncreasedMovementSpeed",
                    "movement_speed",
                    lambda v: f"{v / 100:n}",
                    when=lambda v: v != 0,
                ),
            ),
            damage=(
                *item_fields.WEAPON,
                Column("ReloadTime", "reload_time", lambda v: f"{v / 1000:n}", when=positive),
            ),
            level=_type_level,
            attributes=_type_attribute,
            buffs=_apply_flask_buffs,
            inherent_skill=_type_inherent_skill,
            weapons=WEAPON_CLASSES,
        ),
        **dict.fromkeys(
            ("Amulet", "Ring", "Belt", "Quiver", "Wand", "Staff", "TrapTool"),
            (_type_inherent_skill, _type_level),
        ),
        "Sceptre": (_type_inherent_skill, _type_level, _type_spirit),
        "Active Skill Gem": (ItemBuilder._type_gem,),
        "Meta Skill Gem": (ItemBuilder._type_gem,),
        "Support Skill Gem": (_type_level, ItemBuilder._type_gem),
        **dict.fromkeys(UNCUT_GEM_CLASSES, (_type_uncutgem,)),
        **dict.fromkeys(CURRENCY_CLASSES, (_type_currency,)),
        "StackableCurrency": (
            _type_currency,
            _type_tiered_currency,
            _type_essence,
            _type_liquid_emotion,
            _type_abyss_bones,
        ),
        "SoulCore": (_type_soulcore,),
        "Map": (_type_map,),
        "QuestItem": (_type_quest_item,),
    }

    def _quest_variant(self, item) -> bool:
        kind = game_id(item["ItemClass"])
        if kind == "QuestItem":
            return True
        if kind != "StackableCurrency":
            return False
        try:
            base = self._definition(item["InheritsFrom"], inherited=True)
            definition = self._definition(game_id(item), inherited=False)
        except (KeyError, TypeError, AttributeError, ValueError):
            return False
        if definition is None:
            definition = base
        elif base is not None:
            definition.merge(base)
        return definition is not None and "Quest" in definition

    def _quest_pair(self, reader, name):
        # Breachstone and Raven's Reflection establish the wiki convention for
        # quest versions of currency. Require a real quest and a single twin.
        pair = self._items_named(reader, name)
        if len(pair) != 2:
            return False
        quests = [item for item in pair if self._quest_variant(item)]
        if len(quests) != 1:
            return False
        quest = quests[0]
        other = pair[1] if pair[0] is quest else pair[0]
        if game_id(other["ItemClass"]) not in {
            "Breachstone",
            "PinnacleKeyStackable",
            "MapFragment",
            "StackableCurrency",
        }:
            return False
        art, twin = quest.get("ItemVisualIdentity"), other.get("ItemVisualIdentity")
        if not art or not twin or game_id(art) != game_id(twin):
            return False
        try:
            links = self._index_for("QuestItems.dat64", "BaseItemType").get(quest.rowid)
        except (FileNotFoundError, KeyError):
            return False
        if not links:
            return False
        if not isinstance(links, DatRecord):
            if len(links) != 1:
                return False
            links = links[0]
        return bool(links.get("TriggeredQuestFlag"))

    def _disambiguate(self, kind, fields, item, reader):
        if kind in {"MapFragment", "DivinationCard", "MiscMapItem"}:
            return item["Name"]
        if kind == "QuestItem":
            path = game_id(item).removeprefix("Metadata/Items/QuestItems/Gallows/")
            if part := re.fullmatch(r"Act4/MapFragment([1-4])", path):
                return f"{item['Name']} ({part[1]} of 4)"
        if self._quest_pair(reader, item["Name"]):
            return item["Name"] + (" (quest item)" if self._quest_variant(item) else "")
        return None

    def _flavour_text(self, text: str) -> str:
        return parser.parse_and_handle_description_tags(rr=self.rr, text=text)

    def _process_base_item_type(self, item, fields):
        definition = super()._process_base_item_type(item, fields)
        if fields.get("class_id") == "AtlasCurrency":
            fields["class_id"] = "MapFragment"
        if (
            fields.get("class_id") == "StackableCurrency"
            and definition is not None
            and "Quest" in definition
        ):
            fields["class_id"] = "QuestItem"
        # Ordinary belts receive their default charm-slot implicit outside
        # BaseItemTypes, so it is absent from Implicit_Mods. Special belts
        # carry BeltImplicitCharmSlots1 explicitly; do not duplicate it.
        implicit_mods = item[self.schema.implicits]
        if fields["class_id"] == "Belt" and not any(
            game_id(mod).startswith("BeltImplicitCharmSlots") for mod in implicit_mods
        ):
            for key in [key for key in fields if re.fullmatch(r"implicit\d+", key)]:
                del fields[key]
            fields["implicit1"] = "BeltImplicitCharmSlots2"
            for index, mod in enumerate(implicit_mods, 2):
                fields[f"implicit{index}"] = game_id(mod)
        return definition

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

    _gem_classes = GEM_ITEM_CLASSES
    _compact_gem = staticmethod(compact_gem)

    def _visible(self, items, options):
        if options.item_scope == "gems":
            return _visible_items(items, gems=True)
        return _visible_items(items)

    def _components(self, kind, definition):
        components = self._cls_map.get(kind, ())
        if kind == "Omen":
            components = tuple(
                type(self)._type_omen_currency if fn is type(self)._type_currency else fn
                for fn in components
            )
        alternative = OPTIONAL_CURRENCY_SECTIONS.get(kind)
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
        if getattr(self.specification, "poe2_patch", None) and kind in (
            "Sceptre",
            "Wand",
            "Staff",
        ):
            components = (*components, type(self)._type_attribute)
        return components

    def _get_icon_process(self, fields, base_item_type):
        comp = base_item_type[self.schema.visual]["Composition"]

        def process(img: Image):
            if comp == constants.ITEM_VISUAL_COMPOSITIONS.FLASK:
                img = flask_icon(img, 105, 212)
            return resize_icon(img, 420)

        return process

    _shade_sigil = _shade_map_sigil
