"""
Wiki lua exporter

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/wiki/parsers/skill.py                         |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

This small script reads the data from quest rewards and exports it to a lua
table for use on the unofficial Path of Exile wiki located at:
https://poewiki.net

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import os
import traceback
import warnings
from collections import OrderedDict
from functools import cached_property, partial

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.wiki import parser
from PyPoE.cli.exporter.wiki.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.catalog import SKILL
from PyPoE.cli.exporter.wiki_common.columns import SkillColumn

# Self
from PyPoE.cli.exporter.wiki_common.model import Export
from PyPoE.cli.exporter.wiki_common.skills import (
    write_level,
    write_quality,
    write_summary,
)
from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate
from PyPoE.poe import poe1constants as constants
from PyPoE.poe.file.stat_filters import StatFilterFile
from PyPoE.poe.sim.skills import skill_progression, skill_rows

# =============================================================================
# Globals
# =============================================================================

__all__ = ["SkillHandler"]


# =============================================================================
# Functions
# =============================================================================

# =============================================================================
# Classes
# =============================================================================


class SkillHandler(ExporterHandler):
    def __init__(self, sub_parser):
        SKILL.register(self, sub_parser, SkillParser)


class SkillTemplate(WikiTemplate):
    COPY_KEYS = (
        "skill_icon",
        "skill_screenshot",
    )

    NAME = "Skill"
    INDENT = 40
    ADD_INCLUDE = False


class SkillParserShared(parser.BaseParser):
    _files = [
        # pretty much chain loads everything we need
        "ActiveSkills.datc64",
        "GrantedEffects.datc64",
        "GrantedEffectsPerLevel.datc64",
        "GrantedEffectQualityStats.datc64",
        "GrantedEffectStatSetsPerLevel.datc64",
        "GrantedEffectStatSets.datc64",
    ]

    _SKILL_COLUMN_MAP = (
        SkillColumn(
            "CostAmounts",
            "cost_amounts",
            lambda v: ",".join(map(str, v)),
            when=lambda v: v and v[0] is not None,
            default=[],
        ),
        SkillColumn(
            "CostTypes",
            "cost_types",
            lambda v: ",".join((r["Id"] for r in v)),
            when=lambda v: v and v[0] is not None,
            default=[],
        ),
        SkillColumn("CostMultiplier", "cost_multiplier", "{0:n}".format, support_only=True),
        SkillColumn("StoredUses", "stored_uses", "{0:n}".format, when=bool, default=0),
        SkillColumn(
            "Cooldown", "cooldown", lambda v: "{0:n}".format(v / 1000), when=bool, default=0
        ),
        SkillColumn("VaalSouls", "vaal_souls_requirement", "{0:n}".format, when=bool, default=0),
        SkillColumn("VaalStoredUses", "vaal_stored_uses", "{0:n}".format, when=bool, default=0),
        SkillColumn(
            "SoulGainPreventionDuration",
            "vaal_soul_gain_prevention_time",
            lambda v: "{0:n}".format(v / 1000),
            when=bool,
            default=0,
        ),
        SkillColumn(
            "SpellCritChance",
            "critical_strike_chance",
            lambda v: "{0:n}".format(v / 100),
            when=bool,
            default=0,
        ),
        SkillColumn(
            "AttackCritChance",
            "critical_strike_chance",
            lambda v: "{0:n}".format(v / 100),
            when=bool,
            default=0,
        ),
        SkillColumn(
            "DamageEffectiveness", "damage_effectiveness", lambda v: "{0:n}".format(v / 100 + 100)
        ),
        SkillColumn("BaseMultiplier", "damage_multiplier", lambda v: "{0:n}".format(v / 100 + 100)),
        SkillColumn(
            "AttackSpeedMultiplier", "attack_speed_multiplier", lambda v: "{0:n}".format(v + 100)
        ),
        SkillColumn("BaseDuration", "duration", lambda v: "{0:n}".format(v / 1000), default=0),
        SkillColumn(
            "ManaReservationFlat", "mana_reservation_flat", "{0:n}".format, when=bool, default=0
        ),
        SkillColumn(
            "ManaReservationPercent",
            "mana_reservation_percent",
            lambda v: "{0:n}".format(v / 100),
            when=bool,
            default=0,
        ),
        SkillColumn(
            "LifeReservationFlat", "life_reservation_flat", "{0:n}".format, when=bool, default=0
        ),
        SkillColumn(
            "LifeReservationPercent",
            "life_reservation_percent",
            lambda v: "{0:n}".format(v / 100),
            when=bool,
            default=0,
        ),
        SkillColumn(
            "AttackTime", "attack_time", lambda v: "{0:n}".format(v / 1000), when=bool, default=0
        ),
    )

    _GEM_EFFECT_COLUMNS = [
        "GrantedEffect",
        "GrantedEffect2",
        "GrantedEffectHardmode",
        "GrantedEffect2Hardmode",
    ]

    @cached_property
    def skill_stat_filter(self):
        filters = StatFilterFile()
        filters.read(
            self.file_system.get_file("Metadata/StatDescriptions/skillpopup_stat_filters.txt")
        )
        return filters

    def _skill(self, gra_eff, infobox: OrderedDict, parsed_args, max_level=None):
        act_skill = gra_eff["ActiveSkill"]
        if act_skill:
            try:
                base_skill_id = (
                    act_skill["TransfigureBase"]["Id"]
                    if act_skill["TransfigureBase"]
                    else act_skill["Id"]
                )
                tf = self.tc[self.skill_stat_filter.skills[base_skill_id].translation_file_path]
            except KeyError as e:
                warnings.warn("Missing active skill in stat files: %s" % e.args[0])
                tf = self.tc["skill_stat_descriptions.csd"]
        else:
            tf = self.tc["gem_stat_descriptions.csd"]

        translate = partial(tf.get_translation, lang=self.lang)
        fields = tuple(column.source for column in self._SKILL_COLUMN_MAP)
        rows = skill_rows(self.rr, gra_eff, fields, carry_forward=True)
        progression = skill_progression(rows, gra_eff["StatSet"], translate, max_level)
        if not progression:
            console(f'No level progression found for "{gra_eff["Id"]}". Skipping.', msg=Msg.warning)
            return

        # From ActiveSkills.dat64
        if act_skill:
            if act_skill["Description"]:
                infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(act_skill["Description"].splitlines())
                )
            if act_skill["DisplayedName"]:
                infobox["active_skill_name"] = act_skill["DisplayedName"]
            if act_skill["WeaponRestriction_ItemClassesKeys"]:
                infobox["item_class_id_restriction"] = ", ".join(
                    [c["Id"] for c in act_skill["WeaponRestriction_ItemClassesKeys"]]
                )

        # From GrantedEffects.dat64
        infobox["skill_id"] = gra_eff["Id"]
        if gra_eff["IsSupport"]:
            infobox["is_support"] = True
        else:
            infobox["cast_time"] = gra_eff["CastTime"] / 1000
        if gra_eff["SupportGemLetter"]:
            infobox["support_gem_letter"] = gra_eff["SupportGemLetter"]
        if gra_eff["Attribute"] != constants.ATTRIBUTES.NONE:
            infobox["primary_attribute"] = gra_eff["Attribute"].name_lower

        if progression.max_level > 1:
            infobox["max_level"] = progression.max_level

        quality = self.rr["GrantedEffectQualityStats.dat64"].lookup("GrantedEffectsKey", gra_eff)
        for row in quality:
            write_quality(infobox, row, translate, parser.process_keywords)
        write_summary(
            infobox,
            progression.summary,
            self._SKILL_COLUMN_MAP,
            parser.process_keywords,
            gra_eff["IsSupport"],
        )

        for i, level in enumerate(progression.levels, 1):
            prefix = f"level{i}"
            infobox[prefix] = level.number
            prefix += "_"
            requirement = level.requirement
            if requirement % 1:
                console(
                    f"{gra_eff['Id']} level requirement for level {level.number} is {requirement}",
                    msg=Msg.warning,
                )
            else:
                requirement = int(requirement)
            infobox[prefix + "level_requirement"] = requirement
            write_level(infobox, prefix, level.stats, self._SKILL_COLUMN_MAP, parser.strip_keywords)

        # Skill icon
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
                            self._img_path, "%s skill icon.dds" % (icon_name or gra_eff["Id"])
                        ),
                        parsed_args=parsed_args,
                    )
            if icon_name != skill_name:
                infobox["skill_icon"] = icon_name


class SkillParser(SkillParserShared):
    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._column_index_filter(
                dat_file_name="GrantedEffects.dat64",
                column_id="Id",
                arg_list=parsed_args.skill_id,
            ),
        )

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr["GrantedEffects.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._effects_from_named_skills(
                self._column_index_filter(
                    dat_file_name="ActiveSkills.dat64",
                    column_id="DisplayedName",
                    arg_list=parsed_args.name,
                )
                if parsed_args.name
                else self.rr["ActiveSkills.dat64"]
            ),
        )

    def by_gem(self, parsed_args):
        return self.export(
            parsed_args,
            self._effects_from_gems(
                self._column_index_filter(
                    dat_file_name="GemEffects.dat64",
                    column_id="Id",
                    arg_list=parsed_args.name,
                )
                if parsed_args.name
                else self.rr["GemEffects.dat64"]
            ),
        )

    def _effects_from_named_skills(self, active_skills):
        gra_eff = OrderedDict()
        self.rr["GrantedEffects.dat64"].build_index("ActiveSkill")
        for skill in active_skills:
            if skill["DisplayedName"]:
                for effect in self.rr["GrantedEffects.dat64"].index["ActiveSkill"][skill]:
                    gra_eff[effect["Id"]] = effect
        return gra_eff.values()

    def _effects_from_gems(self, gem_effects):
        gra_eff = OrderedDict()
        for gem in gem_effects:
            for key in self._GEM_EFFECT_COLUMNS:
                effect = gem[key]
                if effect:
                    gra_eff[effect["Id"]] = effect
        return gra_eff.values()

    def export(self, parsed_args, skills):
        self._image_init(parsed_args=parsed_args)
        console("Found %s skills, parsing..." % len(skills))
        for key in self._GEM_EFFECT_COLUMNS:
            self.rr["GemEffects.dat64"].build_index(key)
        self.rr["SkillGems.dat64"].build_index("GemEffects")
        self.rr["ItemExperiencePerLevel.dat64"].build_index("ItemExperienceType")
        r: list[Export] = []
        for skill in skills:
            data = OrderedDict()
            max_level = None
            gem_effect = next(
                (
                    next(iter(self.rr["GemEffects.dat64"].index[key][skill]))
                    for key in self._GEM_EFFECT_COLUMNS
                    if skill in self.rr["GemEffects.dat64"].index[key]
                ),
                None,
            )
            skill_gem = (
                next(iter(self.rr["SkillGems.dat64"].index["GemEffects"][gem_effect]), None)
                if gem_effect
                else None
            )
            if gem_effect and gem_effect["SupportText"]:
                data["gem_description"] = parser.process_keywords(
                    "<br>".join(gem_effect["SupportText"].splitlines())
                )
            if skill_gem:
                levels = self.rr["ItemExperiencePerLevel.dat64"].index["ItemExperienceType"][
                    skill_gem["ExperienceProgression"]
                ]
                max_level = len(levels) if levels else 1

            try:
                self._skill(
                    gra_eff=skill, infobox=data, parsed_args=parsed_args, max_level=max_level
                )
            except Exception:
                console(
                    f"Error when parsing skill \"{skill['Id']}\" at {skill.rowid}:", msg=Msg.error
                )
                console(traceback.format_exc(), msg=Msg.error)

            if not ("skill_id" in data):
                continue
            r.append(
                Export(
                    page="Skill:" + self._format_wiki_title(data["skill_id"]),
                    filename="skill_%s.txt" % data["skill_id"],
                    content=SkillTemplate(data, parsed_args.format),
                    summary="Skill updater",
                )
            )

        return r
