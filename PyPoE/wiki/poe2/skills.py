"""Render PoE 2 skills from the client effect and stat-set tables."""

import os
import posixpath
import re
import traceback
from collections import OrderedDict, defaultdict
from functools import cached_property

from PyPoE.cli.console import Msg, console
from PyPoE.game.formats.translations import (
    MissingIdentifierWarning,
)
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.poe2.skill_stats import (
    hidden_stat_set,
    legacy_level_keys,
    level_axis,
    quality_lines,
    section_values,
    stat_values,
)
from PyPoE.wiki.selection import SkillSelection
from PyPoE.wiki.skill_effects import load_skill_filters, unique_effects
from PyPoE.wiki.skill_fields import POE2_FIELDS
from PyPoE.wiki.skill_progression import SkillLevel, skill_progression

__all__ = ["SkillHandler"]


class UntranslatedSkillStatWarning(MissingIdentifierWarning):
    """The stat has no display string; the wiki output retains its ID and value."""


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
                "Gem name as displayed in game, or internal gem effect ID. "
                "Quote names containing spaces. Omit names to export all gem effects."
            ),
            nargs="*",
            type=str,
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])
        self.add_image_arguments(kwargs["parser"])
        kwargs["parser"].add_argument(
            "--allow-skill-gems",
            action="store_true",
            help="Disable the check that prevents skill gems skill from being exported.",
            dest="allow_skill_gems",
        )


class WikiCondition(parser.WikiCondition):
    COPY_KEYS = (
        "skill_screenshot",
        "skill_screenshot_file",
    )

    NAME = "Skill"
    INDENT = 0
    ADD_INCLUDE = False


class SkillParserShared(parser.BaseParser):
    _TC_KWARGS = {"share_includes": True}
    _files = [
        # pretty much chain loads everything we need
        "ActiveSkills.datc64",
        "GrantedEffects.datc64",
        "GrantedEffectsPerLevel.datc64",
        "GrantedEffectQualityStats.datc64",
        "GrantedEffectStatSetsPerLevel.datc64",
        "GrantedEffectStatSets.datc64",
    ]

    _GEPL_COPY = POE2_FIELDS.effect_fields
    _GESSPL_COPY = POE2_FIELDS.stat_fields

    _GEM_EFFECT_COLUMNS = [
        "GrantedEffect",
    ]

    skill_stat_filter = cached_property(load_skill_filters)

    def _write_stats(self, infobox, stats_and_values, global_prefix):
        # Multiple translation lines can consume the same numeric companion.
        # Cargo needs one value per stat at this level, not one per line.
        seen = {}
        for stat, value in stats_and_values:
            if stat in seen:
                if seen[stat] != value:
                    raise ValueError(f"Conflicting values for {global_prefix}{stat}")
                continue
            seen[stat] = value
            prefix = f"{global_prefix}stat{len(seen)}_"
            infobox[prefix + "id"] = stat
            infobox[prefix + "value"] = value

    def _skill(
        self,
        gra_eff,
        infobox: OrderedDict,
        parsed_args,
        max_level=None,
        msg_name=None,
        skill_gem=None,
        gem_effect=None,
    ):
        def warn(message: str) -> None:
            diagnostics = getattr(parsed_args, "skill_diagnostics", None)
            if diagnostics is not None:
                diagnostics[message] += 1
                if not parsed_args.debug:
                    return
            console(message, msg=Msg.warning)

        if msg_name is None:
            msg_name = game_id(gra_eff)

        stat_set = gra_eff["StatSet"]

        effect_levels = level_axis(
            self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect").get(gra_eff, ()),
            "Level",
        )
        set_levels = level_axis(
            self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet").get(stat_set, ())
            if stat_set is not None
            else (),
            "GemLevel",
        )
        # Only the contiguous primary stat-set axis belongs in the legacy Item block.
        # A local gem review retains and reports both full axes separately.
        display_levels = legacy_level_keys(set_levels)
        gem_item = gem_effect is not None
        if not display_levels and not gem_item:
            raise ValueError(f"{msg_name}: no primary stat-set level 1 for the legacy projection")

        act_skill = gra_eff["ActiveSkill"]
        if act_skill:
            tf = self.tc[act_skill["StatDescription"]]

            if parsed_args.store_images and act_skill["Icon_DDSFile"]:
                file_path = act_skill["Icon_DDSFile"]
                file_path_4k = posixpath.join(
                    posixpath.dirname(file_path), "4k", posixpath.basename(file_path)
                )
                try:
                    data = self.file_system.get_file(file_path_4k)
                except FileNotFoundError:
                    data = self.file_system.get_file(file_path)

                self._write_dds(
                    data=data,
                    out_path=os.path.join(self._img_path, "%s skill icon.dds" % msg_name),
                    parsed_args=parsed_args,
                )
        else:
            tf = self.tc["gem_stat_descriptions.csd"]

        #
        # Output handling for gem infobox
        #

        # From ActiveSkills.dat64
        if act_skill:
            if act_skill["Description"]:
                infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(act_skill["Description"].splitlines())
                )
            if act_skill["DisplayedName"]:
                infobox["active_skill_name"] = act_skill["DisplayedName"]
            if act_skill["WeaponRequirements"]:
                wieldable_classes = act_skill["WeaponRequirements"]["WieldableClasses"]
                infobox["item_class_id_restriction"] = ", ".join(
                    [game_id(wc["ItemClass"]) for wc in wieldable_classes]
                )

                # Text displayed in gem
                reqiured_eq = ""
                if act_skill["WeaponRequirements"]["String"]:
                    reqiured_eq = act_skill["WeaponRequirements"]["String"]["Text"]
                else:
                    wieldable = []
                    for wc in wieldable_classes:
                        if wc["ItemClass"]["ItemClassCategory"]:
                            wieldable.append(wc["ItemClass"]["ItemClassCategory"]["Text"])
                        else:
                            break
                    reqiured_eq = ", ".join(wieldable)

                infobox["equipment_requirement"] = parser.process_keywords(reqiured_eq)

        # From GrantedEffects.dat64
        infobox["skill_id"] = game_id(gra_eff)

        if gra_eff["IsSupport"]:
            infobox["is_support"] = True
        else:
            infobox["cast_time"] = gra_eff["CastTime"] / 1000

        if len(gra_eff["CostTypes"]) > 0:
            infobox["static_cost_types"] = ",".join(game_id(ct) for ct in gra_eff["CostTypes"])
            # cost_types are static so no need for 'static_'?
            # infobox["cost_types"] = ",".join(ct["Id"] for ct in gra_eff["CostTypes"])

        # Module:Skill derives max_level from the emitted progression. An explicit
        # wikitext value is a string and cannot index its numeric level rows.

        self._write_quality(infobox, gra_eff, tf, act_skill)

        if not display_levels:
            warn(f"{msg_name}: no primary stat-set level 1; exporting without progression.")
            return
        levels = [
            SkillLevel(number, effect_levels.get(number), set_levels[number])
            for number in display_levels
        ]
        max_level = min(20, len(levels), max_level if max_level is not None else 20)
        first = 0
        if gem_item and skill_gem is not None and not gra_eff["IsSupport"]:
            tier = skill_gem["CraftingLevel"]
            if 1 < tier <= max_level:
                infobox["gem_min_level"] = tier
                first = tier - 1

        progression = skill_progression(
            levels,
            stat_set,
            tf,
            self.lang,
            effect_fields=self._GEPL_COPY,
            stat_fields=self._GESSPL_COPY,
            first=first,
            last=max_level - 1,
            missing=UntranslatedSkillStatWarning,
            warn_missing_range=lambda key: warn(
                f'{msg_name}: no minimum or maximum level value for "{key}".'
            ),
        )
        summary = progression.summary
        POE2_FIELDS.write(infobox, summary.fields, support=gra_eff["IsSupport"])
        self._write_stats(infobox, summary.values, "static_")
        primary_text = parser.process_keywords(self._format_lines(summary.lines))
        meta_tooltip = gem_item and skill_gem is not None and skill_gem["GemType"] == 2
        sections = self._stat_sections(
            gra_eff,
            gem_effect,
            tf,
            [row.stats for row in levels[first:max_level]],
            primary_text,
            meta_tooltip=meta_tooltip,
            translation_path=act_skill["StatDescription"] if act_skill else None,
        )
        if gem_item:
            for i, (label, text, is_support) in enumerate(sections, 1):
                if label:
                    infobox[f"skill_section{i}_name"] = self._section_label(label)
                if is_support:
                    infobox[f"skill_section{i}_kind"] = "support"
                infobox[f"skill_section{i}_text"] = text.replace("<br>", "\n")
        else:
            infobox["stat_text"] = self._format_lines(
                f"'''{label}'''<br>{text}" if label else text for label, text, _ in sections
            )

        #
        # Output handling for progression
        #

        req_levels = {}
        if skill_gem and not gra_eff["IsSupport"]:
            req_levels = level_axis(
                self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType").get(
                    skill_gem["ItemExperienceType"], ()
                ),
                "ItemCurrentLevel",
            )

        for source, block in progression.levels[:20]:
            level = source.number
            prefix = f"level{level}"
            infobox[prefix] = True  # Legacy presence flag; the suffix is the level.
            prefix += "_"

            if skill_gem is not None and (requirement := req_levels.get(level)) is not None:
                infobox[prefix + "level_requirement"] = requirement["Level"]

                for attr, field in (
                    ("Str", "strength_requirement"),
                    ("Dex", "dexterity_requirement"),
                    ("Int", "intelligence_requirement"),
                ):
                    if skill_gem[attr]:
                        infobox[prefix + field] = gem_stat_requirement(
                            requirement["Level"], skill_gem[attr]
                        )

            POE2_FIELDS.write(infobox, block.fields, prefix)
            if block.lines:
                infobox[prefix + "stat_text"] = parser.strip_keywords(
                    self._format_lines(block.lines)
                )
            self._write_stats(infobox, block.values, prefix)

    def _write_quality(self, infobox, gra_eff, tf, act_skill):
        qual_stats = self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey").get(
            gra_eff, ()
        )

        if qual_stats:
            prefix = "quality_type1_"
            quality_values: dict[str, int] = {}
            lines = []
            for row in qual_stats:
                for stats_key, values_key in (
                    ("Stats", "StatsValuesPermille"),
                    ("AltStats", "AltStatValuesPermille"),
                ):
                    bonus: dict[str, int] = {
                        game_id(stat): amount
                        for stat, amount in zip(row[stats_key], row[values_key], strict=False)
                        if stat is not None and amount
                    }
                    text = quality_lines(tf, bonus, self.lang)
                    if bonus and not text and act_skill:
                        for number, extra in enumerate(gra_eff["AdditionalStatSets"], 1):
                            if extra is None or hidden_stat_set(extra):
                                continue
                            local_tf = self._section_translation(
                                act_skill["StatDescription"], number, tf
                            )
                            if local_tf is not tf and (
                                text := quality_lines(local_tf, bonus, self.lang)
                            ):
                                break
                    lines.extend(text)
                    if stats_key == "Stats":
                        # Keep alternate bonuses in the tooltip without treating
                        # them as standard quality in the numeric template fields.
                        quality_values.update(bonus)
            if lines:
                infobox[prefix + "stat_text"] = parser.process_keywords(
                    self._format_lines(dict.fromkeys(lines))
                )
            breakpoints = sorted({1000 / abs(v) for v in quality_values.values() if abs(v) < 1000})
            if breakpoints:
                infobox[prefix + "breakpoints"] = ",".join(map(str, breakpoints))
            self._write_stats(infobox, quality_values.items(), prefix)

    def _section_label(self, label: str) -> str:
        # Conditional supports can grant both an attack and a spell of the same name.
        def substitute(match: re.Match[str]) -> str:
            tags = self._index_for("GemTags.dat64", "Id").get(match[1])
            return parser.strip_keywords(tags.only()["Name"]) if tags else match[0]

        return re.sub(r"<<support_context_(attack|spell)>>", substitute, label)

    def _section_translation(self, path, index, primary):
        # Numbered stat sets follow source order, including hidden sets. Older
        # skills without separate descriptions reuse the primary dictionary.
        if not path or not path.endswith("/statset_0.csd") or not index:
            return primary
        candidate = f"{path.removesuffix('0.csd')}{index}.csd"
        try:
            return self.tc[candidate]
        except FileNotFoundError:
            return primary

    def _stat_sections(
        self,
        effect,
        gem_effect,
        translation,
        levels,
        primary_text,
        *,
        meta_tooltip=False,
        translation_path=None,
    ):
        additional_effects = gem_effect["AdditionalGrantedEffects"] if gem_effect else ()
        if not effect["AdditionalStatSets"] and not additional_effects:
            return [("", primary_text, False)] if primary_text else []

        def label_for(stat_set, default):
            label = stat_set["Label"]
            return (label["Text"] if label else None) or default

        index = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")
        gem_levels = [row["GemLevel"] for row in levels]
        if not gem_levels:
            return [("", primary_text, False)] if primary_text else []

        def local_rows(stat_set):
            rows = level_axis(index.get(stat_set, ()), "GemLevel")
            return [rows.get(level) for level in gem_levels]

        def inherited_rows(stat_set, rows):
            return [stat_values(stat_set, row) for row in rows]

        def section(stat_set, rows, inherited, tf, default_label):
            tags, values = section_values(stat_set, rows, inherited)
            translated = tf.get_translation(tags, values, full_result=True, lang=self.lang)
            lines = [
                line
                for _, line in sorted(
                    zip(translated.tf_indices, translated.found_lines, strict=True)
                )
                if line
            ]
            if not lines:
                return None
            return label_for(stat_set, default_label), parser.process_keywords(
                self._format_lines(lines)
            )

        primary_set = effect["StatSet"]
        active = effect["ActiveSkill"] if meta_tooltip else None
        primary_label = label_for(primary_set, active["DisplayedName"] if active else "")
        sections = [(primary_label, primary_text, False)] if primary_text else []
        inherited = inherited_rows(primary_set, levels)
        seen = {game_id(primary_set)}
        for index_number, extra in enumerate(effect["AdditionalStatSets"], 1):
            if extra is None or hidden_stat_set(extra) or game_id(extra) in seen:
                continue
            seen.add(game_id(extra))
            local_tf = self._section_translation(translation_path, index_number, translation)
            if result := section(extra, local_rows(extra), inherited, local_tf, ""):
                sections.append((*result, False))

        empty = [{} for _ in levels]
        for granted in additional_effects:
            if not granted or not granted["StatSet"]:
                continue
            active = granted["ActiveSkill"]
            tf = self.tc[active["StatDescription"]] if active else translation
            is_support = meta_tooltip and granted["IsSupport"]
            if is_support:
                tf = self.tc["meta_gem_stat_descriptions.csd"]
            default_label = "Support" if is_support else active["DisplayedName"] if active else ""
            parent = granted["StatSet"]
            parent_rows = local_rows(parent)
            for index_number, stat_set in enumerate((parent, *granted["AdditionalStatSets"])):
                if stat_set is None or hidden_stat_set(stat_set) or game_id(stat_set) in seen:
                    continue
                seen.add(game_id(stat_set))
                base = empty if stat_set == parent else inherited_rows(parent, parent_rows)
                path = active["StatDescription"] if active and not is_support else None
                local_tf = self._section_translation(path, index_number, tf)
                if result := section(stat_set, local_rows(stat_set), base, local_tf, default_label):
                    sections.append((*result, is_support))

        if len(sections) == 1 and sections[0][1] == primary_text:
            return [("", primary_text, False)]
        return sections


class SkillParser(SkillSelection[ExporterResult], SkillParserShared):
    # Selection and rendering load their own tables on demand.
    _files = []
    _LOCALIZED_TRANSLATIONS = True
    # Do not follow unrelated foreign keys (e.g. GemEffects -> Mods).
    # Use the actual schema column, not its virtual alias.
    _RELATION_COLUMNS = {
        "ActiveSkills.dat": ("WeaponRequirements",),
        "ActiveSkillWeaponRequirement.dat": ("WieldableClasses", "String"),
        "WieldableClasses.dat": ("ItemClass",),
        "ItemClasses.dat": ("ItemClassCategory",),
        "GemEffects.dat": ("GrantedEffect", "AdditionalGrantedEffects"),
        "GrantedEffects.dat": ("ActiveSkill", "StatSet", "CostTypes", "AdditionalStatSets"),
        "GrantedEffectsPerLevel.dat": ("GrantedEffect",),
        "GrantedEffectQualityStats.dat": ("GrantedEffect", "Stats", "AltStats"),
        "GrantedEffectStatSets.dat": ("ConstantStats", "ImplicitStats", "IgnoredStats", "Label"),
        "GrantedEffectStatSetsPerLevel.dat": ("StatSet", "FloatStats", "AdditionalStats"),
        "SkillGems.dat": ("BaseItemType", "GemEffects", "ItemExperienceType"),
        "ItemExperiencePerLevel.dat": ("ItemExperienceType",),
    }

    def by_gem(self, parsed_args):
        parsed_args.allow_skill_gems = True
        names = parsed_args.name
        # Older help examples showed a literal "name" before the gem names.
        if len(names) > 1 and names[0] == "name":
            names = names[1:]
        gem_effects = self._gem_effects_by_name(names) if names else self.rr["GemEffects.dat64"]
        return self.export(parsed_args, self._effects_from_gems(gem_effects))

    def _gem_effects_by_name(self, names):
        by_id = self._index_for("GemEffects.dat64", "Id")
        by_name = None
        effects = []
        missing = []
        for name in names:
            if matches := by_id.get(name):
                effects.extend(matches)
                continue
            if by_name is None:
                by_name = defaultdict(list)
                for gem in self.rr["SkillGems.dat64"]:
                    if base_item := gem["BaseItemType"]:
                        by_name[base_item["Name"].casefold()].extend(
                            effect for effect in gem["GemEffects"] if effect is not None
                        )
            if matches := by_name.get(name.casefold()):
                effects.extend(matches)
            else:
                missing.append(name)
        if missing:
            console("Gem names or effect IDs not found:\n" + "\n".join(missing), msg=Msg.warning)
        return effects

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
        if skills and getattr(parsed_args, "allow_skill_gems", False):
            raise ValueError("For PoE 2 gems, use 'pypoe gem export NAME' instead")
        self._image_init(parsed_args=parsed_args)
        console("Found %s skills, parsing..." % len(skills))
        r = ExporterResult()
        if not skills:
            return r
        gem_effect_indexes = [
            self._index_for("GemEffects.dat64", key) for key in self._GEM_EFFECT_COLUMNS
        ]
        for skill in skills:
            if any(skill in index for index in gem_effect_indexes):
                console(
                    f'Skipping gem effect "{game_id(skill)}"; use gem export for its infobox',
                    msg=Msg.warning,
                )
                continue
            data = OrderedDict()
            try:
                self._skill(gra_eff=skill, infobox=data, parsed_args=parsed_args)
            except Exception:
                console(
                    f'Error when parsing skill "{game_id(skill)}" at {skill.rowid}:', msg=Msg.error
                )
                console(traceback.format_exc(), msg=Msg.error)
                continue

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
