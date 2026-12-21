"""Render PoE 2 skills from the client effect and stat-set tables."""

import posixpath
import re
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Unpack, override

from pypoe.game.simulation.poe2_formulas import gem_stat_requirement
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.description_tags import strip_keywords
from pypoe.wiki.game_id import game_id
from pypoe.wiki.gem_constants import gem_name
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.minion_commands import command_target, is_command
from pypoe.wiki.poe2.skill_model import (
    META_GEM_TYPE,
    PERCENT,
    SectionEvidence,
    SkillContext,
    SkillOptions,
    UntranslatedSkillStatWarning,
    display_sections,
    row_id,
)
from pypoe.wiki.poe2.skill_properties import effect_properties
from pypoe.wiki.poe2.skill_quality import SkillQualityMixin
from pypoe.wiki.poe2.skill_sections import SkillSectionMixin
from pypoe.wiki.poe2.skill_stats import (
    MAX_LEVEL,
    Row,
    SkillLevels,
    bool_field,
    int_field,
    lookup_rows,
    number_field,
    projected_count,
    record_field,
    record_list_field,
    text_field,
)
from pypoe.wiki.skill_effects import SkillBuilder
from pypoe.wiki.skill_progression import (
    SkillLevel,
    SkillProgression,
    StatBlock,
    skill_progression,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.game.formats.dat import DatRecord, IndexMap, RelationColumns
    from pypoe.game.formats.translations import TranslationFile
    from pypoe.wiki.model import Record
    from pypoe.wiki.poe2.skill_model import SkillOptionKeys

__all__ = [
    "SectionEvidence",
    "SkillParser",
    "SkillParserShared",
    "UntranslatedSkillStatWarning",
    "display_sections",
    "parser",
]


class SkillParserShared(SkillSectionMixin, SkillQualityMixin):
    GEPL_COPY: tuple[str, ...] = parser.BaseParser.schema.skills.effect_fields
    GESSPL_COPY: tuple[str, ...] = parser.BaseParser.schema.skills.stat_fields
    _GESSPL_COPY: tuple[str, ...] = parser.BaseParser.schema.skills.stat_fields

    def write_stats(
        self,
        infobox: dict[str, object],
        stats_and_values: Iterable[tuple[str, object]],
        global_prefix: str,
    ) -> None:
        self._write_stats(infobox, stats_and_values, global_prefix)

    @override
    def _write_stats(
        self,
        infobox: dict[str, object],
        stats_and_values: Iterable[tuple[str, object]],
        global_prefix: str,
    ) -> None:
        # Multiple translation lines can consume the same numeric companion.
        # Cargo needs one value per stat at this level, not one per line.
        seen: dict[str, object] = {}
        for stat, value in stats_and_values:
            if stat in seen:
                if seen[stat] != value:
                    raise ValueError(f"Conflicting values for {global_prefix}{stat}")
                continue
            seen[stat] = value
        for i, (stat, value) in enumerate(seen.items(), 1):
            infobox[f"{global_prefix}stat{i}_id"] = stat
            infobox[f"{global_prefix}stat{i}_value"] = value

    @override
    def _write_block(
        self,
        fields: dict[str, object],
        block: StatBlock,
        prefix: str | None = None,
        *,
        support: bool = False,
    ) -> None:
        self.schema.skills.write(fields, block.fields, prefix, support=support)
        if bool(bool(prefix) and block.lines):
            fields[prefix + "stat_text"] = strip_keywords(self._format_lines(block.lines))
        self._write_stats(fields, block.values, prefix or "static_")

    def skill(
        self,
        gra_eff: Row,
        infobox: dict[str, object],
        parsed_args: BuilderOptions | None,
        **options: Unpack[SkillOptionKeys],
    ) -> None:
        ctx = SkillContext(gra_eff, infobox, parsed_args, SkillOptions(**options))
        self._skill_run(ctx)

    def _skill_run(self, ctx: SkillContext) -> None:
        self._skill_prepare(ctx)
        self._skill_header(ctx)
        self._skill_requirements(ctx)
        self._skill_effect_fields(ctx)
        self._skill_quality(ctx)
        if not bool(ctx.levels):
            self._skill_warn(
                ctx, f"{ctx.msg_name}: no primary stat-set level 1; exporting without progression."
            )
            return
        self._skill_progression(ctx)

    @staticmethod
    def _skill_warn(ctx: SkillContext, message: str) -> None:
        evidence = ctx.options.evidence
        if evidence is not None:
            evidence.warnings.append(message)
            if not ctx.gem_item:
                return
        diagnostics = (
            getattr(ctx.parsed_args, "skill_diagnostics", None)
            if ctx.parsed_args is not None
            else None
        )
        if diagnostics is not None:
            diagnostics[message] += 1
            if ctx.parsed_args is None or not ctx.parsed_args.debug:
                return
        console(message, msg=Msg.warning)

    def _skill_prepare(self, ctx: SkillContext) -> None:
        options = ctx.options
        ctx.msg_name = options.msg_name if options.msg_name is not None else game_id(ctx.gra_eff)
        stat_set = record_field(ctx.gra_eff, "StatSet")
        if stat_set is None:
            raise ValueError(f"{ctx.msg_name}: missing primary stat set")
        ctx.stat_set = stat_set
        ctx.gem_item = options.gem_effect is not None
        ctx.source = SkillLevels(self._index_for, ctx.gra_eff, options.skill_gem)
        ctx.levels = ctx.source.projection()
        if not bool(ctx.levels) and not ctx.gem_item:
            raise ValueError(
                f"{ctx.msg_name}: no primary stat-set level 1 for the legacy projection"
            )
        if options.evidence is not None and not ctx.gem_item:
            options.evidence.check_progression(ctx.source.primary, ctx.source.timing)
        ctx.act_skill = record_field(ctx.gra_eff, "ActiveSkill")
        ctx.tf = self._skill_translation(ctx)
        ctx.commands = self._skill_commands(ctx)
        ctx.display = (
            record_field(ctx.commands[ctx.gra_eff], "ActiveSkill")
            if ctx.gra_eff in ctx.commands
            else ctx.act_skill
        )

    def _skill_translation(self, ctx: SkillContext) -> TranslationFile:
        act_skill = ctx.act_skill
        if not bool(act_skill):
            return self.tc["gem_stat_descriptions.csd"]
        tf = self.tc[text_field(act_skill, "StatDescription")]
        icon = text_field(act_skill, "Icon_DDSFile")
        parsed_args = ctx.parsed_args
        if bool(parsed_args is not None and parsed_args.store_images and icon):
            file_path_4k = posixpath.join(posixpath.dirname(icon), "4k", posixpath.basename(icon))
            try:
                data = self.file_system.get_file(file_path_4k)
            except FileNotFoundError:
                data = self.file_system.get_file(icon)
            self._write_dds(
                data=data,
                out_path=Path(self._img_path, f"{ctx.msg_name} skill icon.dds"),
                parsed_args=parsed_args,
            )
        return tf

    def _skill_commands(self, ctx: SkillContext) -> dict[Row, Row]:
        commands: dict[Row, Row] = {}
        gem_effect = ctx.options.gem_effect
        if gem_effect is not None:
            effects = (ctx.gra_eff, *record_list_field(gem_effect, "AdditionalGrantedEffects"))
            for granted in effects:
                if bool(
                    bool(granted)
                    and is_command(granted)
                    and (action := command_target(self.rr, granted))
                ):
                    commands[granted] = action
        return commands

    @staticmethod
    def _skill_header(ctx: SkillContext) -> None:
        display = ctx.display
        if bool(display):
            description = text_field(display, "Description")
            if bool(description):
                ctx.infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(description.splitlines())
                )
            displayed = text_field(display, "DisplayedName")
            if bool(displayed):
                ctx.infobox["active_skill_name"] = (
                    gem_name(displayed) if ctx.gem_item else displayed
                )

    def _skill_requirements(self, ctx: SkillContext) -> None:
        requirements = (
            record_field(ctx.act_skill, "WeaponRequirements") if bool(ctx.act_skill) else None
        )
        if not bool(ctx.act_skill) or not bool(requirements):
            return
        classes = record_list_field(requirements, "WieldableClasses")
        ctx.infobox["item_class_id_restriction"] = ", ".join(
            game_id(record_field(wc, "ItemClass")) for wc in classes
        )
        requirement_string = record_field(requirements, "String")
        equipment = (
            text_field(requirement_string, "Text")
            if bool(requirement_string)
            else self._skill_equipment(classes)
        )
        ctx.infobox["equipment_requirement"] = parser.process_keywords(equipment)

    def _skill_equipment(self, classes: Sequence[Row]) -> str:
        categories: list[str] = []
        item_classes = [record_field(wc, "ItemClass") for wc in classes]
        for item_class in sorted((row for row in item_classes if row is not None), key=row_id):
            category = record_field(item_class, "ItemClassCategory")
            name = text_field(item_class, "Name")
            if bool(name):
                # Keep the category link target, but use the localized
                # class name for the tooltip, including irregular plurals.
                if bool(
                    bool(category) and re.fullmatch(r"\[[^|\]]+\]", text_field(category, "Text"))
                ):
                    name = text_field(category, "Text")[:-1] + "|" + name + "]"
                categories.append(name)
            elif bool(bool(category) and text_field(category, "Text")):
                categories.append(text_field(category, "Text"))
            elif self.lang == "English":
                categories.append(game_id(item_class))
        return ", ".join(categories)

    def _skill_effect_fields(self, ctx: SkillContext) -> None:
        infobox = ctx.infobox
        infobox["skill_id"] = game_id(ctx.gra_eff)
        if bool(ctx.gem_item and (speed := self.projectile_speed(ctx.gra_eff))):
            infobox["projectile_speed"] = speed
        ctx.is_support = bool_field(ctx.gra_eff, "IsSupport")
        if ctx.is_support:
            infobox["is_support"] = True
            self._skill_support_reservation(ctx)
        else:
            infobox["cast_time"] = number_field(ctx.gra_eff, "CastTime") / 1000
        cost_types = record_list_field(ctx.gra_eff, "CostTypes")
        if bool(cost_types):
            infobox["static_cost_types"] = ",".join(game_id(ct) for ct in cost_types)

    @staticmethod
    def _skill_support_reservation(ctx: SkillContext) -> None:
        if not ctx.gem_item:
            return
        level = ctx.source.timing.get(1)
        if level is None:
            return
        multiplier = int_field(level, "ReservationMultiplier", 0)
        if bool(multiplier) and multiplier != PERCENT:
            ctx.infobox["reservation_multiplier"] = multiplier

    def _skill_quality(self, ctx: SkillContext) -> None:
        levels = ctx.levels
        ctx.max_level = projected_count(len(levels), support=ctx.gem_item and ctx.is_support)
        ctx.first = 0
        skill_gem = ctx.options.skill_gem
        if (
            not bool(ctx.source.fixed)
            and ctx.gem_item
            and skill_gem is not None
            and not ctx.is_support
        ):
            tier = int_field(skill_gem, "CraftingLevel", 0)
            if tier is not None and 1 < tier <= ctx.max_level:
                ctx.infobox["gem_min_level"] = tier
                ctx.first = tier - 1
        self.write_quality(
            ctx.infobox,
            ctx.gra_eff,
            ctx.tf,
            ctx.act_skill,
            visible=[row.stats for row in levels[ctx.first : ctx.max_level]],
        )
        gem_effect = ctx.options.gem_effect
        if gem_effect is not None:
            self._skill_extra_quality(ctx, gem_effect)

    def _skill_extra_quality(self, ctx: SkillContext, gem_effect: Row) -> None:
        infobox = ctx.infobox
        key = "quality_type1_stat_text"
        existing = infobox.get(key)
        bonuses = existing.split("<br>") if bool(isinstance(existing, str) and existing) else []
        extras = (
            *record_list_field(gem_effect, "AdditionalGrantedEffects"),
            *ctx.commands.values(),
        )
        for extra in extras:
            if not bool(extra):
                continue
            owner = record_field(extra, "ActiveSkill")
            path = (
                text_field(owner, "StatDescription")
                if bool(owner)
                else "meta_gem_stat_descriptions.csd"
            )
            secondary: dict[str, object] = {}
            self.write_quality(secondary, extra, self.tc[path], owner)
            secondary_value = secondary.get(key)
            if bool(isinstance(secondary_value, str) and secondary_value):
                bonuses.extend(secondary_value.split("<br>"))
        if bool(bonuses):
            infobox[key] = "<br>".join(dict.fromkeys(bonuses))

    def _skill_progression(self, ctx: SkillContext) -> None:
        if bool(ctx.source.fixed) and ctx.source.fixed != 1:
            ctx.infobox["gem_fixed_level"] = ctx.source.fixed
        progression = self._skill_progression_data(ctx)
        summary = progression.summary
        self._write_block(ctx.infobox, summary, support=ctx.is_support)
        body = self._skill_body(ctx, summary)
        primary_text = parser.process_keywords(body)
        sections = self._skill_sections(ctx, primary_text)
        self._skill_write_sections(ctx, sections)
        self._skill_write_levels(ctx, progression.levels)

    def _skill_progression_data(self, ctx: SkillContext) -> SkillProgression:
        evidence = ctx.options.evidence
        return skill_progression(
            ctx.levels,
            ctx.stat_set,
            ctx.tf,
            self.lang,
            effect_fields=self.GEPL_COPY,
            stat_fields=self.GESSPL_COPY,
            first=ctx.first,
            last=ctx.max_level - 1,
            missing=UntranslatedSkillStatWarning,
            untranslated=evidence.untranslated if evidence is not None else None,
            warn_missing_range=lambda key: self._skill_warn(
                ctx, f'{ctx.msg_name}: no minimum or maximum level value for "{key}".'
            ),
        )

    def _skill_body(self, ctx: SkillContext, summary: StatBlock) -> str:
        body = self._format_lines(summary.lines)
        # Mana Burst has a public SupportText and a complete trigger condition
        # carrying an obsolete translation marker. Keep other DNT rows visible to audit.
        if ctx.gem_item and game_id(ctx.gra_eff) == "SupportManaFlareTwoPlayer":
            body = body.removeprefix("[DNT-UNUSED] ")
        # The client translation starts at two projectiles. For explicit counts
        # distinguish a single base projectile from an additional projectile.
        if self.lang == "English" and dict(summary.values).get("base_number_of_projectiles") == 1:
            head, _, tail = body.partition("<br>")
            body = "<br>".join(filter(None, (head, "Fires 1 [Projectile]", tail)))
        if ctx.gem_item and ctx.is_support and ctx.max_level == MAX_LEVEL:
            try:
                hint = self._index_for("ClientStrings.dat64", "Id").get(
                    "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent"
                )
            except KeyError, FileNotFoundError:
                hint = None
            if bool(hint):
                body = "<br>".join(filter(None, (text_field(hint.only(), "Text"), body)))
        return body

    def _skill_sections(self, ctx: SkillContext, primary_text: str) -> list[tuple[str, str, bool]]:
        skill_gem = ctx.options.skill_gem
        meta_tooltip = (
            ctx.gem_item
            and skill_gem is not None
            and int_field(skill_gem, "GemType", 0) == META_GEM_TYPE
        )
        gem_effect = ctx.options.gem_effect
        gem_title = text_field(gem_effect, "Name") if bool(ctx.gem_item and gem_effect) else ""
        return self.stat_sections(
            ctx.gra_eff,
            gem_effect,
            ctx.tf,
            [row.stats for row in ctx.levels[ctx.first : ctx.max_level]],
            primary_text,
            meta_tooltip=meta_tooltip,
            commands=ctx.commands,
            gem_title=gem_title or ctx.msg_name,
            translation_path=text_field(ctx.act_skill, "StatDescription")
            if bool(ctx.act_skill)
            else None,
            evidence=ctx.options.evidence,
        )

    def _skill_write_sections(
        self, ctx: SkillContext, sections: Sequence[tuple[str, str, bool]]
    ) -> None:
        if ctx.gem_item:
            for i, (raw_label, text, section_support) in enumerate(sections, 1):
                label = raw_label
                if bool(label) and not parser.visible_name(label):
                    self._skill_warn(ctx, f"Client marks section {i} label as internal: {label}")
                    label = ""
                if bool(label):
                    ctx.infobox[f"skill_section{i}_name"] = self.section_label(label)
                if section_support:
                    ctx.infobox[f"skill_section{i}_kind"] = "support"
                ctx.infobox[f"skill_section{i}_text"] = text.replace("<br>", "\n")
        else:
            ctx.infobox["stat_text"] = self._format_lines(
                f"'''{label}'''<br>{text}" if bool(label) else text for label, text, _ in sections
            )

    def _skill_write_levels(
        self, ctx: SkillContext, levels: Sequence[tuple[SkillLevel, StatBlock]]
    ) -> None:
        for row, block in levels[: ctx.max_level]:
            level = row.number
            prefix = f"level{level}"
            ctx.infobox[prefix] = True  # Legacy presence flag; the suffix is the level.
            prefix += "_"
            skill_gem = ctx.options.skill_gem
            if (
                skill_gem is not None
                and not ctx.is_support
                and (requirement := ctx.source.experience.get(level)) is not None
            ):
                self._skill_write_requirement(ctx, skill_gem, requirement, prefix)
            self._write_block(ctx.infobox, block, prefix, support=ctx.is_support)

    @staticmethod
    def _skill_write_requirement(
        ctx: SkillContext, skill_gem: Row, requirement: Row, prefix: str
    ) -> None:
        required_level = int_field(requirement, "Level", 0)
        if required_level is None:
            required_level = 0
        ctx.infobox[prefix + "level_requirement"] = required_level
        for attr, requirement_field in (
            ("Str", "strength_requirement"),
            ("Dex", "dexterity_requirement"),
            ("Int", "intelligence_requirement"),
        ):
            attr_value = int_field(skill_gem, attr, 0)
            if bool(attr_value):
                ctx.infobox[prefix + requirement_field] = gem_stat_requirement(
                    required_level, attr_value
                )

    @override
    def _additional_properties(
        self,
        granted: Row,
        rows: Sequence[Row | None],
        copied: object,
        parent_skill: Row | None = None,
    ) -> list[str]:
        try:
            strings = self._index_for("ClientStrings.dat64", "Id")
        except KeyError, FileNotFoundError:
            # Some reduced data sources provide translations but no UI labels.
            return []
        timing = self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
        visible = [row for row in rows if row is not None]
        if not bool(visible):
            return []
        lead = effect_properties(
            granted,
            lookup_rows(timing, granted),
            visible,
            strings,
            copied=bool(copied),
            parent_skill=parent_skill,
        )
        if bool(self.lang == "English" and (speed := self.projectile_speed(granted))):
            lead.append(f"Projectile Speed: {speed} metres per second")
        return lead

    @staticmethod
    @override
    def _effect_properties(
        effect: Row,
        timing: Sequence[Row],
        rows: Sequence[Row],
        strings: IndexMap,
        **options: object,
    ) -> list[str]:
        return effect_properties(effect, timing, rows, strings, **options)


class SkillParser(SkillBuilder, SkillParserShared):
    # Do not follow unrelated foreign keys (e.g. GemEffects -> Mods).
    # Use the actual schema column, not its virtual alias.
    _RELATION_COLUMNS: ClassVar[RelationColumns | None] = {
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

    standalone_only: ClassVar[bool] = True

    @classmethod
    def relation_columns(cls) -> RelationColumns | None:
        return cls._RELATION_COLUMNS

    @override
    def _project_skill(
        self, skill: DatRecord | Mapping[str, object], record: Record, parsed_args: BuilderOptions
    ) -> None:
        evidence = SectionEvidence()
        self.skill(skill, record.fields, parsed_args, evidence=evidence)
        if bool(hold := evidence.standalone_hold()):
            record.issues.append(hold)
