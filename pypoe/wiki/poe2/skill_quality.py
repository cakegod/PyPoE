"""Quality bonus rendering for PoE 2 skills."""

from typing import TYPE_CHECKING

from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.skill_model import QUALITY_BREAKPOINT, QualityContext
from pypoe.wiki.poe2.skill_render_base import SkillRenderBase
from pypoe.wiki.poe2.skill_stats import (
    QualityStats,
    Row,
    hidden_stat_set,
    lookup_rows,
    quality_fallback,
    quality_lines,
    record_field,
    record_slots_field,
    section_values,
    text_field,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pypoe.game.formats.translations import StatInput, TranslationFile


class SkillQualityMixin(SkillRenderBase):
    """Render alternate and standard gem quality fields for one skill."""

    def write_quality(
        self,
        infobox: dict[str, object],
        gra_eff: Row,
        tf: TranslationFile,
        act_skill: Row | None,
        *,
        visible: Sequence[Row] = (),
    ) -> None:
        qual_stats = lookup_rows(
            self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey"), gra_eff
        )

        if bool(qual_stats):
            prefix = "quality_type1_"
            quality_values: dict[str, int] = {}
            # Some bonuses modify one operand of a multi-stat description.
            # Keep the owning duration/cap in the lookup but never project it
            # as a numeric quality stat or scale it with quality.
            companions: dict[str, StatInput] = {}
            primary_stat_set = record_field(gra_eff, "StatSet")
            if (
                bool(visible)
                and primary_stat_set is not None
                and game_id(gra_eff)
                in {
                    "ArcticArmourPlayer",
                    "PlagueBearerPlayer",
                    "StoneWardPlayer",
                    "SelfSacrificePlayer",
                }
            ):
                _, companions = section_values(primary_stat_set, visible, [{} for _ in visible])
            context = QualityContext(gra_eff, tf, act_skill, companions)
            lines: list[str] = []
            for row in qual_stats:
                quality = QualityStats(game_id(gra_eff), row)
                if bool(overlap := quality_values.keys() & quality.standard.keys()):
                    raise ValueError(
                        f"{game_id(gra_eff)}: ambiguous quality Stats {sorted(overlap)}"
                    )
                quality_values.update(quality.standard)
                lines.extend(self._quality_bonus_lines(context, quality.standard, standard=True))
                lines.extend(self._quality_bonus_lines(context, quality.alternate, standard=False))
            if bool(lines):
                infobox[prefix + "stat_text"] = parser.process_keywords(
                    self._format_lines(dict.fromkeys(lines))
                )
            breakpoints = sorted(
                {
                    QUALITY_BREAKPOINT / abs(v)
                    for v in quality_values.values()
                    if abs(v) < QUALITY_BREAKPOINT
                }
            )
            if bool(breakpoints):
                infobox[prefix + "breakpoints"] = ",".join(map(str, breakpoints))
            self._write_stats(infobox, quality_values.items(), prefix)

    def _quality_bonus_lines(
        self,
        context: QualityContext,
        bonus: Mapping[str, int],
        *,
        standard: bool,
    ) -> list[str]:
        if not bool(bonus):
            return []

        def render(tf: TranslationFile) -> list[str]:
            return quality_lines(tf, bonus, self.lang, companions=context.companions)

        text = render(context.tf)
        if bool(context.act_skill):
            # Numbered dictionaries follow DAT slots, including absent and hidden rows.
            for number, extra in enumerate(
                record_slots_field(context.gra_eff, "AdditionalStatSets"), 1
            ):
                if extra is None or hidden_stat_set(extra):
                    continue
                local_tf = self._section_translation(
                    text_field(context.act_skill, "StatDescription"), number, context.tf
                )
                if local_tf is not context.tf:
                    text.extend(render(local_tf))
            if not bool(text):
                # Some skills define quality only in the common gem dictionary.
                text = render(self.tc["gem_stat_descriptions.csd"])
        return text or (
            quality_fallback(game_id(context.gra_eff), bonus, self.lang) if standard else []
        )
