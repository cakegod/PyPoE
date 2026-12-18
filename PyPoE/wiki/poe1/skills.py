"""Render PoE 1 skills from the client effect and stat-set tables."""

import warnings

from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.translations import StatInput, StatRange
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.selection import select_indexed_rows
from PyPoE.wiki.skill_effects import SkillBuilder, unique_effects
from PyPoE.wiki.skill_progression import SkillLevel, skill_progression


class SkillParser(SkillBuilder, parser.BaseParser):
    _GEPL_COPY = parser.BaseParser.schema.skills.effect_fields
    _GESSPL_COPY = parser.BaseParser.schema.skills.stat_fields

    _GEM_EFFECT_COLUMNS = [
        "GrantedEffect",
        "GrantedEffect2",
        "GrantedEffectHardmode",
        "GrantedEffect2Hardmode",
    ]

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

    def _skill(self, gra_eff, infobox: dict, parsed_args, max_level=None):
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
        self._write_block(infobox, summary, support=gra_eff["IsSupport"])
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
            self._write_block(infobox, block, prefix, support=gra_eff["IsSupport"])

        if act_skill:
            skill_name, icon_name = self._export_skill_icon(
                act_skill, parsed_args, fallback=lambda: game_id(gra_eff)
            )
            if icon_name != skill_name:
                infobox["skill_icon"] = icon_name

    def _write_quality(self, infobox, gra_eff, tf):
        rows = self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey")
        prefix = "quality_type1_"
        lines: list[str] = []
        breakpoints: set[float] = set()
        stats: list[tuple[str, int | float]] = []
        seen: dict[str, int | float] = {}
        for row in rows.get(gra_eff, ()):
            quality_stat_ids: list[str] = [game_id(r) for r in row["StatsKeys"]]
            raw_values = row["StatsValuesPermille"]
            if len(quality_stat_ids) != len(raw_values):
                msg = (
                    f"{game_id(gra_eff)}: quality StatsKeys and StatsValuesPermille length mismatch"
                )
                raise ValueError(msg)
            if not quality_stat_ids:
                continue

            abs_stats = [abs(v) for v in raw_values]
            lowest = max(50, min(1000, min(abs_stats)))
            breakpoints.update(1000 / v for v in abs_stats if v and v < 1000)

            bp_tr = tf.get_translation(
                tags=quality_stat_ids,
                values=[v / lowest for v in raw_values],
                lang=self.lang,
            )
            q40_tr = tf.get_translation(
                tags=quality_stat_ids,
                values=[v / 25 for v in raw_values],
                lang=self.lang,
            )

            # Use the translation that shows the most values
            # e.g. "(5-100)% chance to not pierce" rather than "Cannot pierce"
            qtr = (
                q40_tr
                if sum(len(ts.slots) for ts in q40_tr.string_instances)
                >= sum(len(ts.slots) for ts in bp_tr.string_instances)
                else bp_tr
            )

            for ts in qtr.string_instances:
                values: list[StatInput] = []
                for stat_id in ts.ids:
                    try:
                        raw_value = raw_values[quality_stat_ids.index(stat_id)]
                        if not isinstance(raw_value, (int, float)):
                            msg = "Expected a numeric permille stat value"
                            raise TypeError(msg)
                        values.append(StatRange(raw_value / 1000, raw_value / 50))
                    except ValueError:
                        values.append(0)
                lines.extend(
                    ts.format_string(
                        values=values,
                        custom_formatter=str,
                    ).string.split("\n")
                )

            for stat_id, value in zip(quality_stat_ids, raw_values, strict=True):
                if stat_id in seen:
                    if seen[stat_id] != value:
                        msg = f"{game_id(gra_eff)}: conflicting quality Stats for {stat_id}"
                        raise ValueError(msg)
                    continue
                seen[stat_id] = value
                stats.append((stat_id, value))

        if lines:
            infobox[prefix + "stat_text"] = parser.process_keywords(self._format_lines(lines))
        if breakpoints:
            infobox[prefix + "breakpoints"] = ",".join(str(v) for v in sorted(breakpoints))
        self._write_stats(infobox, stats, prefix)

    def by_gem(self, parsed_args):
        table = self.rr["GemEffects.dat64"]
        gems = select_indexed_rows(table, "Id", parsed_args.name)
        return self.export(parsed_args, self._effects_from_gems(gems))

    def _effects_from_gems(self, gem_effects):
        return unique_effects(
            effect
            for gem in gem_effects
            for key in self._GEM_EFFECT_COLUMNS
            if (effect := gem[key])
        )

    def _project_skill(self, skill, record, parsed_args):
        data = record.fields
        max_level = None
        gem_effect = skill_gem = None
        for column in self._GEM_EFFECT_COLUMNS:
            if matches := self._index_for("GemEffects.dat64", column).get(skill):
                gem_effect = next(iter(matches))
                gems = self._index_for("SkillGems.dat64", "GemEffects").get(gem_effect, ())
                skill_gem = next(iter(gems), None)
                break
        if gem_effect and gem_effect["SupportText"]:
            data["gem_description"] = parser.process_keywords(
                "<br>".join(gem_effect["SupportText"].splitlines())
            )
        if skill_gem:
            levels = self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType")[
                skill_gem["ExperienceProgression"]
            ]
            max_level = len(levels) if levels else 1

        try:
            self._skill(gra_eff=skill, infobox=data, parsed_args=parsed_args, max_level=max_level)
        except Exception as exc:
            record.issues.append(f"Incomplete skill {record.key}: {exc}")
