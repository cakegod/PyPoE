"""Render PoE 1 skills from the client effect and stat-set tables."""

import os
import traceback
import warnings
from collections import OrderedDict
from collections.abc import Iterable, MutableMapping
from functools import cached_property

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.translations import StatInput, StatRange
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.selection import SkillSelection
from PyPoE.wiki.skill_effects import load_skill_filters, unique_effects
from PyPoE.wiki.skill_fields import POE1_FIELDS
from PyPoE.wiki.skill_progression import SkillLevel, skill_progression

__all__ = ["SkillHandler"]


class SkillHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser("skill", help="Skill data Exporter")
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        skill_sub = self.parser.add_subparsers()

        s_id = skill_sub.add_parser(
            "by_id",
            help="Extract skill information by id.",
        )
        self.add_default_parsers(
            parser=s_id,
            cls=SkillParser,
            func=SkillParser.by_id,
        )
        s_id.add_argument(
            "skill_id",
            help="Id of the area, can be specified multiple times.",
            nargs="+",
        )

        # by row ID
        s_rid = skill_sub.add_parser("by_row", help="Extract skills by rowid.")
        self.add_default_parsers(
            parser=s_rid,
            cls=SkillParser,
            func=SkillParser.by_rowid,
        )
        s_rid.add_argument(
            "start",
            help="Starting index",
            nargs="?",
            type=int,
            default=0,
        )
        s_rid.add_argument(
            "end",
            nargs="?",
            help="Ending index",
            type=int,
        )

        # by skill name
        s_name = skill_sub.add_parser("by_name", help="Extract skills by active skill name.")
        self.add_default_parsers(
            parser=s_name,
            cls=SkillParser,
            func=SkillParser.by_name,
        )
        s_name.add_argument(
            "name",
            help=(
                "Visible name (i.e. the name you see in game). Can be "
                "specified multiple times. If not specified all named "
                "skills will be exported"
            ),
            nargs="*",
            type=str,
        )

        # by gem name
        s_gem = skill_sub.add_parser("by_gem", help="Extract skills by gem name.")
        self.add_default_parsers(
            parser=s_gem,
            cls=SkillParser,
            func=SkillParser.by_gem,
        )
        s_gem.add_argument(
            "name",
            help=(
                "Visible name (i.e. the name you see in game). Can be "
                "specified multiple times. If not specified all named "
                "skills will be exported"
            ),
            nargs="*",
            type=str,
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])
        self.add_image_arguments(kwargs["parser"])


class WikiCondition(parser.WikiCondition):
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

    _GEPL_COPY = POE1_FIELDS.effect_fields
    _GESSPL_COPY = POE1_FIELDS.stat_fields

    _GEM_EFFECT_COLUMNS = [
        "GrantedEffect",
        "GrantedEffect2",
        "GrantedEffectHardmode",
        "GrantedEffect2Hardmode",
    ]

    skill_stat_filter = cached_property(load_skill_filters)

    def _write_stats(
        self,
        infobox: MutableMapping[str, object],
        stats_and_values: Iterable[tuple[object, object]],
        global_prefix: str,
    ) -> None:
        for i, val in enumerate(stats_and_values):
            prefix = "%sstat%s_" % (global_prefix, (i + 1))
            infobox[prefix + "id"] = val[0]
            infobox[prefix + "value"] = val[1]

    def _levels(self, effect):
        effects = self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect").get(effect, ())
        sets = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet").get(
            effect["StatSet"], ()
        )
        by_level = {row["Level"]: row for row in effects}
        by_gem_level = {row["GemLevel"]: row for row in sets}
        if not by_level or not by_gem_level:
            kind = "levels" if not by_level else "level stats"
            console(f'No {kind} found for "{game_id(effect)}". Skipping.', msg=Msg.error)
            return []

        # PoE 1 carries forward the last row of each independently sparse table.
        levels = []
        effect_row = stats = None
        for number in sorted(by_level.keys() | by_gem_level.keys()):
            effect_row = by_level.get(number, effect_row)
            stats = by_gem_level.get(number, stats)
            if effect_row is None or stats is None:
                kind = "level" if effect_row is None else "level stats"
                console(
                    f'Missing {kind} data for "{game_id(effect)}" at level {number}. Skipping.',
                    msg=Msg.error,
                )
                return []
            levels.append(SkillLevel(number, effect_row, stats))
        return levels

    def _skill(self, gra_eff, infobox: OrderedDict, parsed_args, max_level=None):
        levels = self._levels(gra_eff)
        if not levels:
            return

        act_skill = gra_eff["ActiveSkill"]
        if act_skill:
            try:
                base_skill_id = (
                    game_id(act_skill["TransfigureBase"])
                    if act_skill["TransfigureBase"]
                    else game_id(act_skill)
                )
                tf = self.tc[self.skill_stat_filter.skills[base_skill_id].translation_file_path]
            except KeyError as e:
                warnings.warn("Missing active skill in stat files: %s" % e.args[0])
                tf = self.tc["skill_stat_descriptions.csd"]
        else:
            tf = self.tc["gem_stat_descriptions.csd"]

        max_level = len(levels) if max_level is None else min(max_level, len(levels))
        progression = skill_progression(
            levels,
            gra_eff["StatSet"],
            tf,
            self.lang,
            effect_fields=self._GEPL_COPY,
            stat_fields=self._GESSPL_COPY,
            first=0,
            last=max_level - 1,
            warn_missing_range=lambda key: console(
                f'{game_id(gra_eff)} - Neither min or max level value available for "{key}". Investigate.',
                msg=Msg.warning,
            ),
        )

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
                    [game_id(c) for c in act_skill["WeaponRestriction_ItemClassesKeys"]]
                )

        # From GrantedEffects.dat64
        infobox["skill_id"] = game_id(gra_eff)
        if gra_eff["IsSupport"]:
            infobox["is_support"] = True
        else:
            infobox["cast_time"] = gra_eff["CastTime"] / 1000
        if gra_eff["SupportGemLetter"]:
            infobox["support_gem_letter"] = gra_eff["SupportGemLetter"]
        if gra_eff["Attribute"] != constants.ATTRIBUTES.NONE:
            infobox["primary_attribute"] = gra_eff["Attribute"].name_lower

        if max_level > 1:
            infobox["max_level"] = max_level

        self._write_quality(infobox, gra_eff, tf)
        summary = progression.summary
        POE1_FIELDS.write(infobox, summary.fields, support=gra_eff["IsSupport"])
        self._write_stats(infobox, summary.values, "static_")
        infobox["stat_text"] = parser.process_keywords(self._format_lines(summary.lines))

        for i, (level, block) in enumerate(progression.levels, 1):
            infobox[f"level{i}"] = level.number
            prefix = f"level{i}_"
            requirement = max(
                row["PlayerLevelReq"] for row in (level.effect, level.stats) if row is not None
            )
            if requirement % 1 == 0:
                requirement = int(requirement)
            else:
                console(
                    f"{game_id(gra_eff)} level requirement for level {level.number} is {requirement}",
                    msg=Msg.warning,
                )
            infobox[prefix + "level_requirement"] = requirement
            POE1_FIELDS.write(infobox, block.fields, prefix)
            if block.lines:
                infobox[prefix + "stat_text"] = parser.strip_keywords(
                    self._format_lines(block.lines)
                )
            self._write_stats(infobox, block.values, prefix)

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
                            self._img_path, "%s skill icon.dds" % (icon_name or game_id(gra_eff))
                        ),
                        parsed_args=parsed_args,
                    )
            if icon_name != skill_name:
                infobox["skill_icon"] = icon_name

    def _write_quality(self, infobox, gra_eff, tf):
        rows = self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey")
        for row in rows.get(gra_eff, ()):
            prefix = "quality_type1_"

            # Quality stat data
            quality_stat_ids: list[str] = [game_id(r) for r in row["StatsKeys"]]

            abs_stats = [abs(v) for v in row["StatsValuesPermille"]]
            lowest = max(50, min(1000, min(abs_stats)))
            breakpoints = [str(v) for v in sorted({1000 / v for v in abs_stats if v and v < 1000})]

            bp_tr = tf.get_translation(
                tags=quality_stat_ids,
                values=[v / lowest for v in row["StatsValuesPermille"]],
                full_result=True,
                lang=self.lang,
            )
            q40_tr = tf.get_translation(
                tags=quality_stat_ids,
                values=[v / 25 for v in row["StatsValuesPermille"]],
                full_result=True,
                lang=self.lang,
            )

            # Use the translation that shows the most values
            # e.g. "(5-100)% chance to not pierce" rather than "Cannot pierce"
            qtr = (
                q40_tr
                if sum(len(ts.tags) for ts in q40_tr.string_instances)
                >= sum(len(ts.tags) for ts in bp_tr.string_instances)
                else bp_tr
            )

            lines = []
            for ts in qtr.string_instances:
                values: list[StatInput] = []
                for stat_id in ts.parent.parent.ids:
                    try:
                        raw_value = row["StatsValuesPermille"][quality_stat_ids.index(stat_id)]
                        if not isinstance(raw_value, (int, float)):
                            raise TypeError("Expected a numeric permille stat value")
                        values.append(StatRange(raw_value / 1000, raw_value / 50))
                    except ValueError:
                        values.append(0)
                lines.extend(
                    ts.format_string(
                        values=values,
                        is_range=[bool(v) for v in values],
                        custom_formatter=str,
                    ).string.split("\n")
                )

            infobox[prefix + "stat_text"] = parser.process_keywords(self._format_lines(lines))
            if breakpoints:
                infobox[prefix + "breakpoints"] = ",".join(breakpoints)

            self._write_stats(
                infobox,
                zip(quality_stat_ids, row["StatsValuesPermille"], strict=False),
                prefix,
            )


class SkillParser(SkillSelection[ExporterResult], SkillParserShared):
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
        table = self.rr["GrantedEffects.dat64"]
        table.ensure_index("ActiveSkill")
        index = table.index["ActiveSkill"]
        return unique_effects(
            effect for skill in active_skills if skill["DisplayedName"] for effect in index[skill]
        )

    def _effects_from_gems(self, gem_effects):
        return unique_effects(
            effect
            for gem in gem_effects
            for key in self._GEM_EFFECT_COLUMNS
            if (effect := gem[key])
        )

    def export(self, parsed_args, skills):
        self._image_init(parsed_args=parsed_args)
        console("Found %s skills, parsing..." % len(skills))
        for key in self._GEM_EFFECT_COLUMNS:
            self.rr["GemEffects.dat64"].build_index(key)
        self.rr["SkillGems.dat64"].build_index("GemEffects")
        self.rr["ItemExperiencePerLevel.dat64"].build_index("ItemExperienceType")
        r = ExporterResult()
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
                    f'Error when parsing skill "{game_id(skill)}" at {skill.rowid}:', msg=Msg.error
                )
                console(traceback.format_exc(), msg=Msg.error)

            cond = WikiCondition(
                data=data,
                cmdargs=parsed_args,
            )
            if "skill_id" not in data:
                continue
            r.add_result(
                text=cond,
                out_file="skill_%s.txt" % data["skill_id"],
                wiki_page=[
                    {
                        "page": "Skill:" + self._format_wiki_title(data["skill_id"]),
                        "condition": cond,
                    },
                ],
                wiki_message="Skill updater",
            )

        return r
