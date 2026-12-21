"""Gem, support and inherent-skill behavior for the PoE 2 item parser."""

import math
from contextlib import suppress
from typing import TYPE_CHECKING, override

from pypoe.game.formats.dat import DatRecord
from pypoe.game.formats.translations import collect_partial_inputs
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.gems.infobox import gem_name
from pypoe.wiki.poe2.item_constants import (
    INHERENT_SKILL_FIXED_LEVELS,
    INHERENT_SKILL_LEVEL_CLASSES,
    INHERENT_SKILL_MAX_LEVEL,
)
from pypoe.wiki.poe2.item_parser_base import ItemParserBase
from pypoe.wiki.poe2.item_rows import (
    RowLike,
    as_list,
    as_record,
    gem_weights,
    index_get,
    integer,
    lookup,
    record,
    records,
    required_record,
    row_values,
    rowid,
    text,
)
from pypoe.wiki.poe2.skills import SectionEvidence, SkillParserShared

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pypoe.wiki.items import Component, ItemBuilder
    from pypoe.wiki.selection import Row


class ItemSkillMixin(ItemParserBase, SkillParserShared):
    """Skill-related components shared by item and gem rendering."""

    @staticmethod
    def _base_drop_level(row: object) -> int | None:
        level = lookup(row, "DropLevel")
        return level if type(level) is int and level > 0 else None

    def _support_row_level(self, row: RowLike) -> int | None:
        item_class = lookup(row, "ItemClass")
        if item_class is None:
            return None
        try:
            if game_id(item_class) != "UncutSupportGemStackable":
                return None
        except KeyError, TypeError:
            return None
        base = lookup(row, "BaseItemTypes")
        if type(base) is int:
            try:
                base = self.rr["BaseItemTypes.dat64"][base]
            except FileNotFoundError, KeyError, IndexError:
                return None
        return self._base_drop_level(base)

    def _support_item_level(self, tier: object) -> int | None:
        """Read a support gem's unlock item level from the uncut-gem tier ladder.

        Returns:
            The computed value.
        """
        if not isinstance(tier, (int, float, str, bytes, bytearray)):
            return None
        try:
            tier = int(tier)
        except TypeError, ValueError:
            return None
        if tier <= 1:
            return None
        try:
            rows = self._index_for("UncutGemTiers.dat64", "Tier").get(tier, ())
        except FileNotFoundError, KeyError:
            return None
        for row in row_values(rows):
            if bool(level := self._support_row_level(row)):
                return level
        return None

    @override
    def _gem_effect(
        self, infobox: dict[str, object], base_item_type: Row, skill_gem: Row, gem_type: RowLike
    ) -> bool:
        name = text(gem_type, "Name")
        infobox["name"] = gem_name(name or text(base_item_type, "Name"))
        if bool(name):
            infobox["base_item_id"] = infobox.pop("metadata_id")

        weights = gem_weights(skill_gem)
        total = sum(weights.values())
        scale = 100 / total if bool(total) else 1
        for attr, weight in weights.items():
            if (percent := math.floor(weight * scale)) > 0:
                infobox[attr + "_percent"] = percent

        infobox["gem_tags"] = parser.strip_keywords(
            ", ".join(
                text(gt, "Name") for gt in records(gem_type, "GemTags") if bool(text(gt, "Name"))
            )
        )

        infobox["gem_tier"] = lookup(skill_gem, "CraftingLevel")
        infobox["gem_effect_id"] = game_id(gem_type)

        ge = required_record(gem_type, "GrantedEffect")

        infobox["skill_id"] = game_id(ge)
        additional = as_list(gem_type, "AdditionalGrantedEffects")
        if bool(additional):
            infobox["additional_skill_ids"] = ", ".join(game_id(a) for a in additional)

        if bool(lookup(ge, "IsSupport")):
            self._support_details(infobox, skill_gem, gem_type)

        primary: dict[str, object] = {}
        evidence = SectionEvidence()
        with collect_partial_inputs() as missing:
            self.skill(
                gra_eff=ge,
                infobox=primary,
                parsed_args=self._parsed_args,
                msg_name=text(base_item_type, "Name"),
                skill_gem=skill_gem if isinstance(skill_gem, DatRecord) else None,
                gem_effect=gem_type,
                evidence=evidence,
            )
        evidence.partial_inputs = missing
        sources = getattr(self._parsed_args, "section_sources", None)
        if sources is not None:
            sources[game_id(gem_type)] = evidence

        infobox.update(primary)

        return True

    def _support_details(
        self, infobox: dict[str, object], skill_gem: Row, gem_type: RowLike
    ) -> None:
        item_level = self._support_item_level(lookup(skill_gem, "CraftingLevel"))
        if item_level is not None:
            infobox["support_item_level"] = item_level
        support = self._index_for("SupportGems.dat64", "SkillGem").get(rowid(skill_gem))
        support_gem = as_record(support)
        if support_gem is not None:
            infobox["support_gem_category"] = ", ".join(
                text(family, "Text") for family in records(support_gem, "Family")
            )
            flavour = record(support_gem, "FlavourText")
            if flavour is not None:
                infobox["flavour_text"] = parser.parse_and_handle_description_tags(
                    rr=self.rr,
                    text=text(flavour, "Text"),
                )
            # Untiered supports can have an explicit unlock level, like lineage gems.
            if bool(lookup(support_gem, "IsLineage")) or (
                not bool(lookup(skill_gem, "CraftingLevel"))
                and integer(skill_gem, "MinLevelReq") > 1
            ):
                infobox["required_level"] = integer(skill_gem, "MinLevelReq")
            else:
                with suppress(KeyError):
                    del infobox["required_level"]
                with suppress(KeyError):
                    del infobox["drop_level"]
        if bool(support_text := text(gem_type, "SupportText")):
            infobox["gem_description"] = parser.process_keywords(support_text)

    def _inherent_base_skills(self, item: Row) -> dict[str, RowLike | None]:
        by_item = self.index_for("ItemInherentSkills.dat64", "BaseItemType")
        skills: dict[str, RowLike | None] = {}
        for item_row in row_values(by_item.get(rowid(item))):
            for skill in records(item_row, "SkillsGranted"):
                effects = records(skill, "GemEffects")
                if not bool(effects):
                    continue
                effect = record(effects[0], "GrantedEffect")
                if effect is not None:
                    skills[game_id(effect)] = effect
        return skills

    def _add_character_skills(self, item: Row, skills: dict[str, RowLike | None]) -> None:
        for mod in records(item, "Implicit_Mods"):
            for row in row_values(index_get(self._character_skills, mod)):
                # Conditional off-hand grants don't apply to every item.
                if bool(lookup(row, "Flag0")):
                    continue
                skill_gem = record(row, "SkillGem")
                if skill_gem is None:
                    continue
                effects = records(skill_gem, "GemEffects")
                if not bool(effects):
                    continue
                effect = record(effects[0], "GrantedEffect")
                if effect is not None:
                    skills[game_id(effect)] = effect

    def _write_inherent_skills(
        self, fields: dict[str, object], skills: Mapping[str, RowLike | None], class_id: str
    ) -> None:
        for number, (skill_id, effect) in enumerate(skills.items(), 1):
            prefix = f"inherent_skill{number}_"
            fields[prefix + "id"] = skill_id
            if skill_id in INHERENT_SKILL_FIXED_LEVELS:
                fields[prefix + "min_level"] = 0
                fields[prefix + "max_level"] = 0
            elif class_id in INHERENT_SKILL_LEVEL_CLASSES:
                levels = self.index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
                maximum = max(
                    (integer(row, "Level") for row in row_values(index_get(levels, effect))),
                    default=0,
                )
                if maximum > 1:
                    # The wiki derives the minimum from the item's required level.
                    fields[prefix + "max_level"] = min(maximum, INHERENT_SKILL_MAX_LEVEL)

    def _type_uncutgem(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del linked
        class_id = game_id(lookup(item, "ItemClass"))
        if class_id == "UncutSkillGemStackable":
            if "Quest" in game_id(item):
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

        client_strings = self.rr["ClientStrings.dat64"].index["Id"]
        fields["help_text"] = text(client_strings[help_text], "Text")
        fields["description"] = text(client_strings[desc_text], "Text").replace("{0}", "#")

        return True

    def _base_gem_component(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool | list[dict[str, object]]:
        del linked
        return self._type_gem(fields, item)

    base_gem_component: Component = _base_gem_component
    uncutgem_component: Component = _type_uncutgem
