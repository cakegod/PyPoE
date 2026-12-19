"""Render PoE 1 skills from the client effect and stat-set tables."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar, Protocol, runtime_checkable

from typing_extensions import override

from pypoe.game.constants import poe1 as constants
from pypoe.game.formats.translations import StatInput, StatProgression, TranslationFile
from pypoe.game.storage.common import ParserError
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe1 import parser
from pypoe.wiki.poe1.parser import (
    RowValue,
    as_row,
    index_rows,
    row_field,
    row_number,
    row_records,
    row_text,
    row_values,
)
from pypoe.wiki.selection import select_indexed_rows
from pypoe.wiki.skill_effects import SkillBuilder
from pypoe.wiki.skill_progression import SkillLevel, SkillProgression, skill_progression

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.export.render import ExporterResult
    from pypoe.game.formats.dat import DatRecord
    from pypoe.game.formats.translations import TranslationResult
    from pypoe.wiki.model import Record


_SKILL_FAILURES = (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError, ParserError)


class _Translations(Protocol):
    def get_translation(
        self,
        *,
        tags: Sequence[str],
        values: Mapping[str, StatInput] | list[StatInput],
        lang: str | None,
    ) -> TranslationResult: ...


@runtime_checkable
class _NameLower(Protocol):
    @property
    def name_lower(self) -> str: ...


def _number(value: object) -> int | float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    raise TypeError(f"Expected a number, got {type(value).__name__}")


_QUALITY_PERMILLE = 1000


@dataclass(frozen=True, slots=True)
class _QualityRowData:
    stat_ids: list[str]
    raw_values: list[object]
    numeric_values: list[int | float]
    lowest: int | float


@dataclass(slots=True)
class _QualityAccumulator:
    lines: list[str] = field(default_factory=list)
    breakpoints: set[float] = field(default_factory=set)
    stats: list[tuple[str, int | float]] = field(default_factory=list)
    seen: dict[str, int | float] = field(default_factory=dict)


class SkillParser(SkillBuilder, parser.BaseParser):
    _GEPL_COPY: ClassVar[tuple[str, ...]] = parser.BaseParser.schema.skills.effect_fields
    _GESSPL_COPY: ClassVar[tuple[str, ...]] = parser.BaseParser.schema.skills.stat_fields

    _GEM_EFFECT_COLUMNS: ClassVar[tuple[str, ...]] = (
        "GrantedEffect",
        "GrantedEffect2",
        "GrantedEffectHardmode",
        "GrantedEffect2Hardmode",
    )

    def _levels(self, effect: DatRecord | Mapping[str, object]) -> list[SkillLevel]:
        effects = index_rows(
            self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect"), effect
        )
        stat_set = row_field(effect, "StatSet")
        sets = index_rows(
            self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet"), stat_set
        )
        by_level: dict[int, RowValue] = {}
        for row in effects:
            level = row_field(row, "Level")
            if isinstance(level, int) and not isinstance(level, bool):
                by_level[level] = row
        by_gem_level: dict[int, RowValue] = {}
        for row in sets:
            gem_level = row_field(row, "GemLevel")
            if isinstance(gem_level, int) and not isinstance(gem_level, bool):
                by_gem_level[gem_level] = row
        if not by_level or not by_gem_level:
            kind = "levels" if not by_level else "level stats"
            console(f'No {kind} found for "{game_id(effect)}". Skipping.', msg=Msg.error)
            return []

        # PoE 1 carries forward the last row of each independently sparse table.
        levels: list[SkillLevel] = []
        effect_row: RowValue | None = None
        stats: RowValue | None = None
        for number in sorted(by_level.keys() | by_gem_level.keys()):
            found_effect = by_level.get(number)
            if found_effect is not None:
                effect_row = found_effect
            found_stats = by_gem_level.get(number)
            if found_stats is not None:
                stats = found_stats
            if effect_row is None or stats is None:
                kind = "level" if effect_row is None else "level stats"
                console(
                    f'Missing {kind} data for "{game_id(effect)}" at level {number}. Skipping.',
                    msg=Msg.error,
                )
                return []
            levels.append(SkillLevel(number, effect_row, stats))
        return levels

    def _skill_translations(self, act_skill: RowValue | None) -> TranslationFile:
        if act_skill is None:
            return self.tc["gem_stat_descriptions.csd"]
        try:
            base = as_row(row_field(act_skill, "TransfigureBase"))
            base_skill_id = game_id(base if base is not None else act_skill)
            return self.tc[self.skill_stat_filter.skills[base_skill_id].translation_file_path]
        except KeyError as exc:
            warnings.warn(f"Missing active skill in stat files: {exc.args[0]}", stacklevel=2)
            return self.tc["skill_stat_descriptions.csd"]

    def _skill_progression(
        self,
        gra_eff: DatRecord | Mapping[str, object],
        levels: list[SkillLevel],
        stat_set: DatRecord | Mapping[str, object],
        tf: TranslationFile,
        max_level: int,
    ) -> SkillProgression:
        return skill_progression(
            levels,
            stat_set,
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

    @staticmethod
    def _write_active_skill_fields(infobox: dict[str, object], act_skill: object) -> None:
        description = row_text(act_skill, "Description")
        if description:
            infobox["gem_description"] = parser.process_keywords(
                "<br>".join(description.splitlines())
            )
        displayed_name = row_text(act_skill, "DisplayedName")
        if displayed_name:
            infobox["active_skill_name"] = displayed_name
        restrictions = row_records(act_skill, "WeaponRestriction_ItemClassesKeys")
        if restrictions:
            infobox["item_class_id_restriction"] = ", ".join(
                game_id(restriction) for restriction in restrictions
            )

    @staticmethod
    def _write_effect_header_fields(
        infobox: dict[str, object],
        gra_eff: DatRecord | Mapping[str, object],
        max_level: int,
    ) -> bool:
        infobox["skill_id"] = game_id(gra_eff)
        is_support = bool(row_field(gra_eff, "IsSupport"))
        if is_support:
            infobox["is_support"] = True
        else:
            infobox["cast_time"] = row_number(gra_eff, "CastTime") / 1000
        letter = row_text(gra_eff, "SupportGemLetter")
        if letter:
            infobox["support_gem_letter"] = letter
        attribute = row_field(gra_eff, "Attribute")
        if attribute != constants.ATTRIBUTES.NONE:
            if not isinstance(attribute, _NameLower):
                raise TypeError(f"Expected an attribute constant, got {type(attribute).__name__}")
            infobox["primary_attribute"] = attribute.name_lower
        if max_level > 1:
            infobox["max_level"] = max_level
        return is_support

    @staticmethod
    def _level_requirement(
        gra_eff: DatRecord | Mapping[str, object], level: SkillLevel
    ) -> int | float:
        requirements = [row_number(level.stats, "PlayerLevelReq")]
        if level.effect is not None:
            requirements.append(row_number(level.effect, "PlayerLevelReq"))
        requirement = max(requirements)
        if requirement % 1 == 0:
            return int(requirement)
        console(
            f"{game_id(gra_eff)} level requirement for level {level.number} is {requirement}",
            msg=Msg.warning,
        )
        return requirement

    def _write_progression_levels(
        self,
        infobox: dict[str, object],
        gra_eff: DatRecord | Mapping[str, object],
        progression: SkillProgression,
        *,
        support: bool,
    ) -> None:
        for i, (level, block) in enumerate(progression.levels, 1):
            infobox[f"level{i}"] = level.number
            prefix = f"level{i}_"
            infobox[prefix + "level_requirement"] = self._level_requirement(gra_eff, level)
            self._write_block(infobox, block, prefix, support=support)

    def _export_skill_suffix(
        self,
        infobox: dict[str, object],
        gra_eff: DatRecord | Mapping[str, object],
        act_skill: RowValue,
        parsed_args: BuilderOptions,
    ) -> None:
        def fallback() -> str:
            return game_id(gra_eff)

        skill_name, icon_name = self._export_skill_icon(act_skill, parsed_args, fallback=fallback)
        if icon_name != skill_name:
            infobox["skill_icon"] = icon_name

    def _skill(
        self,
        gra_eff: DatRecord | Mapping[str, object],
        infobox: dict[str, object],
        parsed_args: BuilderOptions,
        max_level: int | None = None,
    ) -> None:
        levels = self._levels(gra_eff)
        if not levels:
            return
        act_skill = as_row(row_field(gra_eff, "ActiveSkill"))
        tf = self._skill_translations(act_skill)
        max_level = len(levels) if max_level is None else min(max_level, len(levels))
        stat_set = as_row(row_field(gra_eff, "StatSet"))
        if stat_set is None:
            raise ValueError(f"{game_id(gra_eff)} has no stat set")
        progression = self._skill_progression(gra_eff, levels, stat_set, tf, max_level)
        if act_skill is not None:
            self._write_active_skill_fields(infobox, act_skill)
        is_support = self._write_effect_header_fields(infobox, gra_eff, max_level)
        self._write_quality(infobox, gra_eff, tf)
        summary = progression.summary
        self._write_block(infobox, summary, support=is_support)
        infobox["stat_text"] = parser.process_keywords(self._format_lines(summary.lines))
        self._write_progression_levels(infobox, gra_eff, progression, support=is_support)
        if act_skill is not None:
            self._export_skill_suffix(infobox, gra_eff, act_skill, parsed_args)

    @staticmethod
    def _quality_row_data(
        gra_eff: DatRecord | Mapping[str, object],
        row: RowValue,
    ) -> _QualityRowData | None:
        quality_stat_ids = [str(game_id(stat)) for stat in row_records(row, "StatsKeys")]
        raw_values = row_values(row, "StatsValuesPermille")
        if len(quality_stat_ids) != len(raw_values):
            raise ValueError(
                f"{game_id(gra_eff)}: quality StatsKeys and StatsValuesPermille length mismatch"
            )
        if not quality_stat_ids:
            return None
        numeric_values = [_number(value) for value in raw_values]
        abs_stats = [abs(value) for value in numeric_values]
        lowest = max(50, min(_QUALITY_PERMILLE, *abs_stats))
        return _QualityRowData(quality_stat_ids, list(raw_values), numeric_values, lowest)

    @staticmethod
    def _add_quality_breakpoints(data: _QualityRowData, totals: _QualityAccumulator) -> None:
        totals.breakpoints.update(
            _QUALITY_PERMILLE / value
            for value in (abs(item) for item in data.numeric_values)
            if value and value < _QUALITY_PERMILLE
        )

    def _translate_quality_row(
        self,
        tf: _Translations,
        data: _QualityRowData,
        totals: _QualityAccumulator,
    ) -> None:
        bp_tr = tf.get_translation(
            tags=data.stat_ids,
            values=[value / data.lowest for value in data.numeric_values],
            lang=self.lang,
        )
        q40_tr = tf.get_translation(
            tags=data.stat_ids,
            values=[value / 25 for value in data.numeric_values],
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
                    raw_value = _number(data.raw_values[data.stat_ids.index(stat_id)])
                    values.append(StatProgression(raw_value / 1000, raw_value / 50))
                except ValueError:
                    values.append(0)
            totals.lines.extend(
                ts.format_string(values=values, custom_formatter=str).string.split("\n")
            )

    @staticmethod
    def _record_quality_stats(
        gra_eff: DatRecord | Mapping[str, object],
        data: _QualityRowData,
        totals: _QualityAccumulator,
    ) -> None:
        for stat_id, value in zip(data.stat_ids, data.numeric_values, strict=True):
            if stat_id in totals.seen:
                if totals.seen[stat_id] != value:
                    raise ValueError(f"{game_id(gra_eff)}: conflicting quality Stats for {stat_id}")
                continue
            totals.seen[stat_id] = value
            totals.stats.append((stat_id, value))

    def _write_quality(
        self,
        infobox: dict[str, object],
        gra_eff: DatRecord | Mapping[str, object],
        tf: _Translations,
    ) -> None:
        index = self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey")
        prefix = "quality_type1_"
        totals = _QualityAccumulator()
        for row in index_rows(index, gra_eff):
            data = self._quality_row_data(gra_eff, row)
            if data is None:
                continue
            self._add_quality_breakpoints(data, totals)
            self._translate_quality_row(tf, data, totals)
            self._record_quality_stats(gra_eff, data, totals)
        if totals.lines:
            infobox[prefix + "stat_text"] = parser.process_keywords(
                self._format_lines(totals.lines)
            )
        if totals.breakpoints:
            infobox[prefix + "breakpoints"] = ",".join(str(v) for v in sorted(totals.breakpoints))
        self._write_stats(infobox, totals.stats, prefix)

    def by_gem(self, parsed_args: BuilderOptions) -> ExporterResult:
        table = self.rr["GemEffects.dat64"]
        gems = select_indexed_rows(table, "Id", parsed_args.name)
        return self.export(parsed_args, self._effects_from_gems(gems))

    def _effects_from_gems(self, gem_effects: Iterable[object]) -> list[RowValue]:
        effects: dict[str, RowValue] = {}
        for gem in gem_effects:
            for key in self._GEM_EFFECT_COLUMNS:
                if effect := row_field(gem, key):
                    row = as_row(effect)
                    if row is not None:
                        effects[game_id(row)] = row
        return list(effects.values())

    @override
    def _project_skill(
        self, skill: DatRecord | Mapping[str, object], record: Record, parsed_args: BuilderOptions
    ) -> None:
        data = record.fields
        max_level: int | None = None
        gem_effect: RowValue | None = None
        skill_gem: RowValue | None = None
        for column in self._GEM_EFFECT_COLUMNS:
            matches = index_rows(self._index_for("GemEffects.dat64", column), skill)
            if matches:
                gem_effect = matches[0]
                gems = index_rows(self._index_for("SkillGems.dat64", "GemEffects"), gem_effect)
                skill_gem = gems[0] if gems else None
                break
        if gem_effect is not None:
            support_text = row_text(gem_effect, "SupportText")
            if support_text:
                data["gem_description"] = parser.process_keywords(
                    "<br>".join(support_text.splitlines())
                )
        if skill_gem is not None:
            levels = index_rows(
                self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType"),
                row_field(skill_gem, "ExperienceProgression"),
            )
            max_level = len(levels) if levels else 1

        try:
            self._skill(gra_eff=skill, infobox=data, parsed_args=parsed_args, max_level=max_level)
        except _SKILL_FAILURES as exc:
            record.issues.append(f"Incomplete skill {record.key}: {exc}")
