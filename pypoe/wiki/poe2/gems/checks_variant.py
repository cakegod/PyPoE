"""Check one projected gem variant against its client records."""

import re
from typing import Protocol, final
lazy from collections.abc import Mapping

from pypoe.export.context import DataContext, use_data_context
from pypoe.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader
from pypoe.wiki.game_id import game_id
from pypoe.wiki.gem_format import gem_field
from pypoe.wiki.poe2.gems.checks_progression import check_progression
from pypoe.wiki.poe2.gems.checks_rows import (
    add_finding,
    comma_fields,
    numeric,
    row_dat_records,
    row_flag,
    row_ids,
    row_int,
    row_number,
    row_numbers,
    row_record,
    row_record_like,
    row_text,
)
from pypoe.wiki.poe2.gems.checks_sections import check_description, section_findings
from pypoe.wiki.poe2.gems.checks_stats import check_stats
from pypoe.wiki.poe2.minion_commands import command_target, is_command
from pypoe.wiki.poe2.skill_stats import Row, SkillLevels, hidden_stat_set
lazy from pypoe.wiki.poe2.skills import SectionEvidence


class _CheckSource(Protocol):
    rr: RelationalReader
    data_context: DataContext

    def index_for(self, table_name: str, column: str) -> IndexMap: ...
    def projectile_speed(self, effect: Row) -> str | None: ...


@final
class _VariantAudit:
    def __init__(
        self,
        source: _CheckSource,
        arguments: Mapping[str, str],
        gem: Row,
        variant: Row,
        evidence: SectionEvidence | None,
    ) -> None:
        self.source = source
        self.arguments = arguments
        self.gem = gem
        self.variant = variant
        self.evidence = evidence
        effect = row_record(variant, "GrantedEffect")
        if effect is None:
            raise TypeError("Gem variant has no GrantedEffect")
        self.effect: DatRecord = effect
        self.owner: Row | None = row_record(effect, "StatSet")
        self.levels: SkillLevels = SkillLevels(source.index_for, effect, gem)
        self.support: bool = row_flag(effect, "IsSupport")
        self.additional: list[DatRecord] = row_dat_records(variant, "AdditionalGrantedEffects")
        self.quality: list[Row] = []

    def run(self) -> list[dict[str, object]]:
        findings = self._progression_findings()
        findings.extend(self._link_findings())
        findings.extend(self._property_findings())
        self._description_findings(findings)
        findings.extend(self._quality_findings())
        self._owner_section_findings(findings)
        findings.extend(self._evidence_findings())
        findings.extend(self._stat_findings())
        return findings

    def _progression_findings(self) -> list[dict[str, object]]:
        findings = check_progression(
            self.arguments,
            fixed_level=self.levels.fixed,
            primary=self.levels.primary,
            timing=self.levels.timing,
            experience=self.levels.experience,
            cost_types=row_ids(self.effect, "CostTypes"),
            attributes={
                "strength": row_int(self.gem, "Str"),
                "dexterity": row_int(self.gem, "Dex"),
                "intelligence": row_int(self.gem, "Int"),
            },
            tier=row_int(self.gem, "CraftingLevel"),
            support=self.support,
        )
        if self.evidence is not None:
            for key, gaps in self.evidence.missing.items():
                add_finding(
                    findings, "review", "missing_secondary_levels", owner=key, levels=sorted(gaps)
                )
        return findings

    def _link_findings(self) -> list[dict[str, object]]:
        findings: list[dict[str, object]] = []
        secondary = [game_id(other) for other in self.additional]
        actual = comma_fields(self.arguments.get("additional_skill_ids", ""))
        tier = row_int(self.gem, "CraftingLevel")
        if actual != secondary or not numeric(self.arguments.get("gem_tier"), tier):
            add_finding(
                findings,
                "error",
                "wrong_effect_links_or_tier",
                expected_secondary=secondary,
                actual_secondary=actual,
                expected_tier=tier,
                actual_tier=self.arguments.get("gem_tier"),
            )
        return findings

    def _property_findings(self) -> list[dict[str, object]]:
        findings: list[dict[str, object]] = []
        expected_cast = None if self.support else row_number(self.effect, "CastTime") / 1000
        expected_speed = self.source.projectile_speed(self.effect)
        if not numeric(self.arguments.get("projectile_speed"), expected_speed):
            add_finding(
                findings,
                "error",
                "wrong_projectile_speed",
                expected=expected_speed,
                actual=self.arguments.get("projectile_speed"),
            )
        if (self.arguments.get("is_support") == "True") != self.support or not numeric(
            self.arguments.get("cast_time"), expected_cast
        ):
            add_finding(
                findings,
                "error",
                "wrong_support_or_cast_time",
                expected_cast_time=expected_cast,
                actual=self.arguments.get("cast_time"),
            )
        return findings

    def _commands(self, findings: list[dict[str, object]]) -> Row | None:
        active = row_record_like(self.effect, "ActiveSkill")
        for granted in (self.effect, *self.additional):
            if not is_command(granted):
                continue
            target = command_target(self.source.rr, granted)
            if target is None:
                add_finding(
                    findings, "review", "unresolved_minion_command", command=game_id(granted)
                )
            elif granted == self.effect:
                active = row_record_like(target, "ActiveSkill")
        return active

    def _description_findings(self, findings: list[dict[str, object]]) -> None:
        active = self._commands(findings)
        description = (
            "<br>".join(row_text(active, "Description").splitlines()) if active is not None else ""
        )
        if not bool(description) and self.support:
            description = row_text(self.variant, "SupportText")
        with use_data_context(self.source.data_context):
            findings.extend(check_description(self.arguments, description))
        if bool(re.search(r"\{\d+\}", self.arguments["name"])):
            add_finding(findings, "review", "unresolved_name_placeholder")
        if any(
            "[DNT" in value or "[UNUSED" in value or "<<" in value
            for key, value in self.arguments.items()
            if gem_field(key).tooltip
        ):
            add_finding(findings, "review", "unlocalized_tooltip")

    def _quality_findings(self) -> list[dict[str, object]]:
        findings: list[dict[str, object]] = []
        quality_match = self.source.index_for(
            "GrantedEffectQualityStats.dat64", "GrantedEffectsKey"
        ).get(self.effect)
        self.quality = list(quality_match) if isinstance(quality_match, IndexResult) else []
        if not bool(self.arguments.get("quality_type1_stat_text")) and any(
            any(row_numbers(row, "StatsValuesPermille"))
            or any(row_numbers(row, "AltStatValuesPermille"))
            for row in self.quality
        ):
            add_finding(findings, "review", "quality_has_no_display_text")
        return findings

    def _owner_section_findings(self, findings: list[dict[str, object]]) -> None:
        owners: dict[str, Row] = {}
        for granted in (self.effect, *self.additional):
            candidates: list[DatRecord] = []
            stat_set = row_record(granted, "StatSet")
            if stat_set is not None:
                candidates.append(stat_set)
            candidates.extend(row_dat_records(granted, "AdditionalStatSets"))
            for stat_set in candidates:
                if not hidden_stat_set(stat_set):
                    owners[game_id(stat_set)] = stat_set
        findings.extend(
            section_findings(
                self.arguments,
                owners,
                self.source.index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet"),
                self.evidence.text if self.evidence is not None else {},
                primary=self.owner,
            )
        )

    def _evidence_findings(self) -> list[dict[str, object]]:
        if self.evidence is None:
            return []
        findings: list[dict[str, object]] = []
        for message in self.evidence.warnings:
            add_finding(findings, "review", "renderer_warning", message=message)
        if bool(self.evidence.partial_inputs):
            inputs = sorted(self.evidence.partial_inputs)
            add_finding(
                findings,
                "review",
                "partial_translation_inputs",
                stats=inputs,
                message="Translation assumed zero for missing inputs: " + ", ".join(inputs),
            )
        if bool(self.evidence.untranslated):
            # Missing CSD text for a private flag does not imply a missing
            # tooltip. Require positive evidence before excluding a stat.
            index = self.source.index_for("Stats.dat64", "Id")
            unresolved: list[str] = []
            for key in sorted(self.evidence.untranslated):
                rows = index.get(key, ())
                if len(rows) != 1 or rows[0]["IsPublic"] is not False:
                    unresolved.append(key)
            if bool(unresolved):
                add_finding(
                    findings,
                    "review",
                    "untranslated_public_stats",
                    stats=unresolved,
                    message="Missing translation for public or unresolved stats: "
                    + ", ".join(unresolved),
                )
        return findings

    def _stat_findings(self) -> list[dict[str, object]]:
        return check_stats(
            self.arguments,
            self.owner,
            self.levels.primary,
            self.quality,
            fixed_level=self.levels.fixed,
            support=self.support,
        )


def variant_findings(
    source: _CheckSource,
    arguments: Mapping[str, str],
    gem: Row,
    variant: Row,
    evidence: SectionEvidence | None,
) -> list[dict[str, object]]:
    return _VariantAudit(source, arguments, gem, variant, evidence).run()
