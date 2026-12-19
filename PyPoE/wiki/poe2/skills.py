"""Render PoE 2 skills from the client effect and stat-set tables."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, TypeVar

from typing_extensions import override

from PyPoE.game.formats.dat import DatRecord, RelationColumns
from PyPoE.game.formats.translations import (
    MissingIdentifierWarning,
    StatInput,
    StatNumber,
    TranslationFile,
)
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.description_tags import strip_keywords
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.gem_constants import gem_name
from PyPoE.wiki.poe2 import parser as parser
from PyPoE.wiki.poe2.minion_commands import command_target, is_command
from PyPoE.wiki.poe2.skill_properties import (
    effect_properties,
    section_attack_damage,
    section_critical_chance,
)
from PyPoE.wiki.poe2.skill_stats import (
    QualityStats,
    Row,
    SkillLevels,
    bool_field,
    field,
    hidden_stat_set,
    int_field,
    legacy_level_keys,
    level_axis,
    level_values,
    lookup_rows,
    number_field,
    quality_lines,
    record_field,
    record_list_field,
    record_slots_field,
    section_values,
    text_field,
    value_list,
)
from PyPoE.wiki.poe2.skill_stats import quality_fallback as quality_fallback
from PyPoE.wiki.skill_effects import SkillBuilder, SkillProjection
from PyPoE.wiki.skill_progression import StatBlock, skill_progression

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from PyPoE.export.options import BuilderOptions
    from PyPoE.wiki.model import Record

_CONTEXT_SUFFIX = re.compile(r"\((?:<<support_context_(?:attack|spell)>>|\[Matching\|[AS]\])\)$")
_PERCENT = 100
_MAX_LEVEL = 20
_META_GEM_TYPE = 2
_QUALITY_BREAKPOINT = 1000


def _rowid(row: Row) -> int:
    return int(row.rowid) if isinstance(row, DatRecord) else 0


SectionT = TypeVar("SectionT")


def display_sections(groups: Sequence[Sequence[SectionT]], order: Sequence[int]) -> list[SectionT]:
    if not order or len(set(order)) != len(order) or any(not 0 <= i < len(groups) for i in order):
        return [section for group in groups for section in group]
    visible = [groups[i] for i in order]
    # Living Lightning omits a duplicate summon. Keep unlisted unique content
    # until a capture confirms it should be hidden too.
    extra = [group for i, group in enumerate(groups) if i not in order and group not in visible]
    return [section for group in visible + extra for section in group]


# Projectiles.dat has no foreign key to GrantedEffects. Keep the association
# explicit, but read the speed from the selected build rather than a wiki page.
_PROJECTILE_IDS = {
    f"{name}Player": f"Metadata/Projectiles/{name}"
    for name in [
        "ArohonguiBloodMoon",
        "ClusterGrenade",
        "CobraLash",
        "ElectrocutingArrow",
        "EscapeShot",
        "EtherealKnives",
        "ExplosiveGrenade",
        "Fireball",
        "FlashGrenade",
        "FreezingSalvo",
        "FreezingShards",
        "FrostDarts",
        "IceShot",
        "LightningArrow",
        "MagneticSalvo",
        "MaligarosPerfection",
        "MoltenBlast",
        "OilGrenade",
        "PestilentVolley",
        "PoisonBurstArrow",
        "RainOfArrows",
        "ShockGrenade",
        "Soulrend",
        "SpiralVolley",
        "ToxicGrenade",
        "TriggeredDeadlyCurrent",
        "Twister",
        "WhirlingBlades",
    ]
} | {
    skill: f"Metadata/Projectiles/{projectile}"
    # Each projectile can supply several effects, including triggered variants.
    for projectile, skills in {
        "ArmourPiercingBoltBurstShot": "FragmentationRoundsPlayer",
        "ArmourPiercingBoltPowerShot": "HighVelocityRoundsPlayer",
        "ArmourPiercingBoltRapidShot": "ArmourPiercingBoltsPlayer",
        "ArtilleryBallistaBolt": "SiegeBallistaProjectilePlayer",
        "BallLightningPlayer": "BallLightningPlayer",
        "BallisticFleshChunk": """
            TriggeredFleshChunksOnKillPlayer TriggeredSupportDismemberPlayer
            TriggeredSupportGougePlayer
            """,
        "BallisticIceChunk": """
            EscapeShotIceFragmentPlayer IceFragmentsFreezingTrapPlayer IceFragmentsPlayer
            IceTippedArrowsIceFragmentPlayer ShardOfWinterFragmentsPlayer
            TriggeredSupportFrozenSpiteIceFragmentPlayer
            TriggeredSupportSplinteringIceIceFragmentAttackPlayer
            TriggeredSupportSplinteringIceIceFragmentSpellPlayer
            """,
        "BallisticIceChunkBloodMoon": """
            ArohonguiBloodMoonFragmentsPlayer TriggeredBloodMoonCrystalPlayer
            """,
        "Bloodstalker": "BloodstalkerProjectilePlayer",
        "BoneSpikePlayer": "BonestormPlayer",
        "Caltrop": "TriggeredCaltropsPlayer TriggeredTrailOfCaltropsPlayer",
        "ChannelledSnipeDefaultProjectile": "SnipePlayer",
        "ChargedBladeBoltArcProjectile": "ChargedArcBoltsPlayer ChargedSlashPlayer",
        "ClusterTrapBomblets": "ClusterTrapPlayer",
        "DarkEffigy": "DarkEffigyProjectilePlayer",
        "DefaultArrow": "MeleeBowPlayer",
        "FireDjinnFireRune": "FireRuneFireDjinn",
        "FireTornadoShotArrow": "BlazingVortexPlayer",
        "Fireball": "FireboltPlayer",
        "FlameEffigy": "FlameEffigyProjectilePlayer",
        "FreezingBoltBurstShot": "PermafrostBoltsPlayer",
        "FreezingBoltPowerShot": "GlacialBoltPlayer",
        "FreezingBoltRapidShot": "IceShardsPlayer",
        "FreezingBoltSiegeCascade": "HailstormRoundsPlayer",
        "FrozenSphere": "EyeOfWinterPlayer",
        "GasCloudArrow": "GasArrowPlayer",
        "GravenStakeProjectile": "GravenStakesPlayer",
        "GreaterFrostbolt": "FrostboltPlayer",
        "HaemocrystalFragment": "TriggeredHaemocrystalsPlayer",
        "IncendiaryBoltBurstShot": "IncendiaryShotPlayer",
        "IncendiaryBoltPowerShot": "ExplosiveShotPlayer",
        "IncendiaryBoltSiegeCascade": "SiegeCascadePlayer",
        "LightningBurstSpear": "LightningSpearPlayer",
        "LightningRodRainArrow": "LightningRodPlayer",
        "NightfallShieldProjectile": "NightfallSoaringMidnightPlayer",
        "OverchargedSpear": "StormLancePlayer",
        "PoisonVineArrow": "VineArrowPlayer",
        "PoisonousConcoction": """
            AcidicConcoctionPlayer BleedingConcoctionPlayer ExplosiveConcoctionPlayer
            FulminatingConcoctionPlayer ShatteringConcoctionPlayer
            """,
        "PowerShotDefaultBolt": "MeleeCrossbowPlayer",
        "ProjectileArcProjectile": "ArcPlayer BrinerotArcingLightningPlayer",
        "RapidShotDefaultBolt": "RapidShotPlayer",
        "RapidShotRequiem": "CrossbowRequiemPlayer",
        "RemoteSpear": "ExplosiveSpearPlayer",
        "RuneForgedBlade": "TriggeredRuneforgedBladesPlayer",
        "ShieldThrowShieldRig": "ShieldThrowPlayer",
        "ShockGrenadeSulphite": "SulphiteGrenadePlayer",
        "ShockingArrow": "StormcallerArrowPlayer",
        "Siphon": "EssenceDrainPlayer",
        "Spark": "TriggeredEmpoweredSparkPlayer TriggeredEmpoweredSparkPlayerTwo",
        "StormblastBoltBurstShot": "ShockburstShardsPlayer",
        "StormblastBoltPowerShot": "PlasmaBlastPlayer",
        "StormblastBoltRapidShot": "GalvanicRoundsPlayer",
        "StormblastBoltSiegeCascade": "StormblastBoltsPlayer",
        "SwordAssaultOne": "SeethingMetalProjectilePlayer SeethingMetalReservationPlayer",
        "TornadoShotArrow": "TornadoShotPlayer",
        "TriggeredDeadlyCurrent": "TriggeredDeadlyCurrentAttackPlayer",
        "VolcanicEruptionProjectile": """
            AncestralCryPlayer AncestralCryProjectilePlayer AncestralCryShockwavePlayer
            TriggeredVolcanicEruptionPlayer
            """,
        "VolcanicSlamMortar": "VolcanicFissurePlayer",
        "VolcanoProjectile": "VolcanoPlayer",
        "WandProjectileChaosbolt": "WeaponGrantedChaosboltPlayer",
        "WindPalmProjectile": "StaggeringPalmProjectilePlayer",
        "WindstormLance": "WhirlwindLancePlayer",
        "glacial_lance": "GlacialLancePlayer",
    }.items()
    for skill in skills.split()
}


@dataclass(frozen=True, slots=True)
class _QualityContext:
    gra_eff: Row
    tf: TranslationFile
    act_skill: Row | None
    companions: Mapping[str, StatInput]


class UntranslatedSkillStatWarning(MissingIdentifierWarning):
    """The stat has no display string; the wiki output retains its ID and value."""


@dataclass(slots=True)
class SectionEvidence:
    """Keep translated text and source gaps separate from the draft."""

    text: dict[str, str] = dataclass_field(default_factory=dict)
    missing: dict[str, set[int]] = dataclass_field(default_factory=dict)
    warnings: list[str] = dataclass_field(default_factory=list)
    untranslated: set[str] = dataclass_field(default_factory=set)
    partial_inputs: set[str] = dataclass_field(default_factory=set)

    def check_progression(self, stats: Mapping[int, object], timing: Mapping[int, object]) -> None:
        # A standalone skill has no experience table. Only check through
        # its last evidenced level in the wiki's playable window.
        known = (stats.keys() | timing.keys()) & set(range(1, 21))
        expected = set(range(1, max(known, default=0) + 1))
        for kind, gaps in (
            ("primary", expected - stats.keys()),
            ("effect", known - timing.keys()),
        ):
            if gaps:
                levels = ", ".join(map(str, sorted(gaps)))
                self.warnings.append(f"Missing {kind} level{'s' if len(gaps) > 1 else ''} {levels}")

    def check(self, owner: Row, rows: Mapping[int, Row], expected: Iterable[int]) -> None:
        # A constant-only set need not have per-level rows. Once it scales,
        # a missing row is not evidence that the stat really fell to zero.
        if rows and not hidden_stat_set(owner) and (gaps := set(expected) - rows.keys()):
            self.missing.setdefault(game_id(owner), set()).update(gaps)

    def standalone_hold(self) -> str:
        secondary = [
            f"Missing secondary levels ({owner}): {', '.join(map(str, sorted(levels)))}"
            for owner, levels in self.missing.items()
        ]
        return "; ".join(self.warnings + secondary)


class SkillParserShared(SkillProjection, parser.BaseParser):
    GEPL_COPY: tuple[str, ...] = parser.BaseParser.schema.skills.effect_fields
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
                    msg = f"Conflicting values for {global_prefix}{stat}"
                    raise ValueError(msg)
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
        if prefix and block.lines:
            fields[prefix + "stat_text"] = strip_keywords(self._format_lines(block.lines))
        self._write_stats(fields, block.values, prefix or "static_")

    def skill(
        self,
        gra_eff: Row,
        infobox: dict[str, object],
        parsed_args: BuilderOptions | None,
        msg_name: str | None = None,
        skill_gem: Row | None = None,
        gem_effect: Row | None = None,
        evidence: SectionEvidence | None = None,
    ) -> None:
        def warn(message: str) -> None:
            if evidence is not None:
                evidence.warnings.append(message)
                if not gem_item:
                    return
            diagnostics = (
                getattr(parsed_args, "skill_diagnostics", None) if parsed_args is not None else None
            )
            if diagnostics is not None:
                diagnostics[message] += 1
                if parsed_args is None or not parsed_args.debug:
                    return
            console(message, msg=Msg.warning)

        if msg_name is None:
            msg_name = game_id(gra_eff)

        stat_set = record_field(gra_eff, "StatSet")
        if stat_set is None:
            msg = f"{msg_name}: missing primary stat set"
            raise ValueError(msg)

        gem_item = gem_effect is not None
        source = SkillLevels(self._index_for, gra_eff, skill_gem)
        levels = source.projection()
        if not levels and not gem_item:
            msg = f"{msg_name}: no primary stat-set level 1 for the legacy projection"
            raise ValueError(msg)
        if evidence is not None and not gem_item:
            evidence.check_progression(source.primary, source.timing)

        act_skill = record_field(gra_eff, "ActiveSkill")
        if act_skill:
            tf = self.tc[text_field(act_skill, "StatDescription")]

            icon = text_field(act_skill, "Icon_DDSFile")
            if parsed_args is not None and parsed_args.store_images and icon:
                file_path = icon
                file_path_4k = posixpath.join(
                    posixpath.dirname(file_path), "4k", posixpath.basename(file_path)
                )
                try:
                    data = self.file_system.get_file(file_path_4k)
                except FileNotFoundError:
                    data = self.file_system.get_file(file_path)

                self._write_dds(
                    data=data,
                    out_path=Path(self._img_path, f"{msg_name} skill icon.dds"),
                    parsed_args=parsed_args,
                )
        else:
            tf = self.tc["gem_stat_descriptions.csd"]

        #
        # Output handling for gem infobox
        #

        commands: dict[Row, Row] = {}
        if gem_effect is not None:
            effects = (gra_eff, *record_list_field(gem_effect, "AdditionalGrantedEffects"))
            for granted in effects:
                if granted and is_command(granted) and (action := command_target(self.rr, granted)):
                    commands[granted] = action

        # The command is the player skill. Only its text comes from the minion.
        display = (
            record_field(commands[gra_eff], "ActiveSkill") if gra_eff in commands else act_skill
        )
        if display:
            description = text_field(display, "Description")
            if description:
                infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(description.splitlines())
                )
            displayed = text_field(display, "DisplayedName")
            if displayed:
                infobox["active_skill_name"] = gem_name(displayed) if gem_item else displayed
        requirements = record_field(act_skill, "WeaponRequirements") if act_skill else None
        if act_skill and requirements:
            classes = record_list_field(requirements, "WieldableClasses")
            infobox["item_class_id_restriction"] = ", ".join(
                game_id(record_field(wc, "ItemClass")) for wc in classes
            )
            requirement_string = record_field(requirements, "String")
            if requirement_string:
                equipment = text_field(requirement_string, "Text")
            else:
                categories: list[str] = []
                item_classes = [record_field(wc, "ItemClass") for wc in classes]
                for item_class in sorted(
                    (row for row in item_classes if row is not None), key=_rowid
                ):
                    category = record_field(item_class, "ItemClassCategory")
                    name = text_field(item_class, "Name")
                    if name:
                        # Keep the category link target, but use the localized
                        # class name for the tooltip, including irregular plurals.
                        if category and re.fullmatch(r"\[[^|\]]+\]", text_field(category, "Text")):
                            name = text_field(category, "Text")[:-1] + "|" + name + "]"
                        categories.append(name)
                    elif category and text_field(category, "Text"):
                        categories.append(text_field(category, "Text"))
                    elif self.lang == "English":
                        categories.append(game_id(item_class))
                equipment = ", ".join(categories)
            infobox["equipment_requirement"] = parser.process_keywords(equipment)

        # From GrantedEffects.dat64
        infobox["skill_id"] = game_id(gra_eff)

        if gem_item and (speed := self.projectile_speed(gra_eff)):
            infobox["projectile_speed"] = speed

        is_support = bool_field(gra_eff, "IsSupport")
        if is_support:
            infobox["is_support"] = True
            if gem_item and (level := source.timing.get(1)):
                multiplier = int_field(level, "ReservationMultiplier", 0)
                if multiplier and multiplier != _PERCENT:
                    infobox["reservation_multiplier"] = multiplier
        else:
            infobox["cast_time"] = number_field(gra_eff, "CastTime") / 1000

        cost_types = record_list_field(gra_eff, "CostTypes")
        if cost_types:
            infobox["static_cost_types"] = ",".join(game_id(ct) for ct in cost_types)

        # Module:Skill derives max_level from the emitted progression. An explicit
        # wikitext value is a string and cannot index its numeric level rows.

        # Supports with a full progression scale with the socketed gem.
        # Short legacy support progressions retain the single-level summary.
        scaled_support = gem_item and is_support and len(levels) >= _MAX_LEVEL
        limit = 1 if gem_item and is_support and not scaled_support else _MAX_LEVEL
        max_level = min(limit, len(levels))
        first = 0
        if not source.fixed and gem_item and skill_gem is not None and not is_support:
            tier = int_field(skill_gem, "CraftingLevel", 0)
            if tier is not None and 1 < tier <= max_level:
                infobox["gem_min_level"] = tier
                first = tier - 1

        self.write_quality(
            infobox, gra_eff, tf, act_skill, visible=[row.stats for row in levels[first:max_level]]
        )
        if gem_effect is not None:
            # Keep numeric quality slots owned by the primary effect. The
            # displayed bonuses can also come from a separately granted skill.
            key = "quality_type1_stat_text"
            existing = infobox.get(key)
            bonuses = existing.split("<br>") if isinstance(existing, str) and existing else []
            for extra in (
                *record_list_field(gem_effect, "AdditionalGrantedEffects"),
                *commands.values(),
            ):
                if not extra:
                    continue
                owner = record_field(extra, "ActiveSkill")
                path = (
                    text_field(owner, "StatDescription")
                    if owner
                    else "meta_gem_stat_descriptions.csd"
                )
                secondary: dict[str, object] = {}
                self.write_quality(secondary, extra, self.tc[path], owner)
                secondary_value = secondary.get(key)
                if isinstance(secondary_value, str) and secondary_value:
                    bonuses.extend(secondary_value.split("<br>"))
            if bonuses:
                infobox[key] = "<br>".join(dict.fromkeys(bonuses))

        if not levels:
            warn(f"{msg_name}: no primary stat-set level 1; exporting without progression.")
            return
        if source.fixed and source.fixed != 1:
            infobox["gem_fixed_level"] = source.fixed
        progression = skill_progression(
            levels,
            stat_set,
            tf,
            self.lang,
            effect_fields=self.GEPL_COPY,
            stat_fields=self._GESSPL_COPY,
            first=first,
            last=max_level - 1,
            missing=UntranslatedSkillStatWarning,
            untranslated=evidence.untranslated if evidence is not None else None,
            warn_missing_range=lambda key: warn(
                f'{msg_name}: no minimum or maximum level value for "{key}".'
            ),
        )
        summary = progression.summary
        self._write_block(infobox, summary, support=is_support)
        body = self._format_lines(summary.lines)
        # Mana Burst has a public SupportText and a complete trigger condition
        # carrying an obsolete translation marker. Keep other DNT rows visible to audit.
        if gem_item and game_id(gra_eff) == "SupportManaFlareTwoPlayer":
            body = body.removeprefix("[DNT-UNUSED] ")
        # The client translation starts at two projectiles. For explicit counts
        # distinguish a single base projectile from an additional projectile.
        if self.lang == "English" and dict(summary.values).get("base_number_of_projectiles") == 1:
            head, _, tail = body.partition("<br>")
            body = "<br>".join(filter(None, (head, "Fires 1 [Projectile]", tail)))
        if scaled_support:
            try:
                hint = self._index_for("ClientStrings.dat64", "Id").get(
                    "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent"
                )
            except (KeyError, FileNotFoundError):
                hint = None
            if hint:
                body = "<br>".join(filter(None, (text_field(hint.only(), "Text"), body)))
        primary_text = parser.process_keywords(body)
        meta_tooltip = (
            gem_item
            and skill_gem is not None
            and int_field(skill_gem, "GemType", 0) == _META_GEM_TYPE
        )
        gem_title = text_field(gem_effect, "Name") if gem_item and gem_effect else ""
        sections = self.stat_sections(
            gra_eff,
            gem_effect,
            tf,
            [row.stats for row in levels[first:max_level]],
            primary_text,
            meta_tooltip=meta_tooltip,
            commands=commands,
            gem_title=gem_title or msg_name,
            translation_path=text_field(act_skill, "StatDescription") if act_skill else None,
            evidence=evidence,
        )
        if gem_item:
            for i, (raw_label, text, section_support) in enumerate(sections, 1):
                label = raw_label
                if label and not parser.visible_name(label):
                    warn(f"Client marks section {i} label as internal: {label}")
                    label = ""
                if label:
                    infobox[f"skill_section{i}_name"] = self.section_label(label)
                if section_support:
                    infobox[f"skill_section{i}_kind"] = "support"
                infobox[f"skill_section{i}_text"] = text.replace("<br>", "\n")
        else:
            infobox["stat_text"] = self._format_lines(
                f"'''{label}'''<br>{text}" if label else text for label, text, _ in sections
            )

        #
        # Output handling for progression
        #

        for row, block in progression.levels[:20]:
            level = row.number
            prefix = f"level{level}"
            infobox[prefix] = True  # Legacy presence flag; the suffix is the level.
            prefix += "_"

            if (
                skill_gem is not None
                and not is_support
                and (requirement := source.experience.get(level)) is not None
            ):
                required_level = int_field(requirement, "Level", 0)
                if required_level is None:
                    required_level = 0
                infobox[prefix + "level_requirement"] = required_level

                for attr, requirement_field in (
                    ("Str", "strength_requirement"),
                    ("Dex", "dexterity_requirement"),
                    ("Int", "intelligence_requirement"),
                ):
                    attr_value = int_field(skill_gem, attr, 0)
                    if attr_value:
                        infobox[prefix + requirement_field] = gem_stat_requirement(
                            required_level, attr_value
                        )

            self._write_block(infobox, block, prefix, support=is_support)

    def projectile_speed(self, effect: Row) -> str | None:
        projectile = _PROJECTILE_IDS.get(game_id(effect))
        if projectile:
            try:
                match = self._index_for("Projectiles.dat64", "Id").get(projectile)
            except FileNotFoundError:
                return None
            if match and (speed := number_field(match.only(), "ProjectileSpeed")):
                return f"{speed / 100:g}"
        return None

    def _additional_properties(
        self,
        granted: Row,
        rows: Sequence[Row | None],
        copied: object,
        parent_skill: Row | None = None,
    ) -> list[str]:
        try:
            strings = self._index_for("ClientStrings.dat64", "Id")
        except (KeyError, FileNotFoundError):
            # Some reduced data sources provide translations but no UI labels.
            return []
        timing = self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
        visible = [row for row in rows if row is not None]
        if not visible:
            return []
        lead = effect_properties(
            granted,
            lookup_rows(timing, granted),
            visible,
            strings,
            copied=bool(copied),
            parent_skill=parent_skill,
        )
        if self.lang == "English" and (speed := self.projectile_speed(granted)):
            lead.append(f"Projectile Speed: {speed} metres per second")
        return lead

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

        if qual_stats:
            prefix = "quality_type1_"
            quality_values: dict[str, int] = {}
            # Some bonuses modify one operand of a multi-stat description.
            # Keep the owning duration/cap in the lookup but never project it
            # as a numeric quality stat or scale it with quality.
            companions: dict[str, StatInput] = {}
            primary_stat_set = record_field(gra_eff, "StatSet")
            if (
                visible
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
            context = _QualityContext(gra_eff, tf, act_skill, companions)
            lines: list[str] = []
            for row in qual_stats:
                quality = QualityStats(game_id(gra_eff), row)
                if overlap := quality_values.keys() & quality.standard.keys():
                    msg = f"{game_id(gra_eff)}: ambiguous quality Stats {sorted(overlap)}"
                    raise ValueError(msg)
                quality_values.update(quality.standard)
                lines.extend(self._quality_bonus_lines(context, quality.standard, standard=True))
                lines.extend(self._quality_bonus_lines(context, quality.alternate, standard=False))
            if lines:
                infobox[prefix + "stat_text"] = parser.process_keywords(
                    self._format_lines(dict.fromkeys(lines))
                )
            breakpoints = sorted(
                {
                    _QUALITY_BREAKPOINT / abs(v)
                    for v in quality_values.values()
                    if abs(v) < _QUALITY_BREAKPOINT
                }
            )
            if breakpoints:
                infobox[prefix + "breakpoints"] = ",".join(map(str, breakpoints))
            self._write_stats(infobox, quality_values.items(), prefix)

    def _quality_bonus_lines(
        self,
        context: _QualityContext,
        bonus: Mapping[str, int],
        *,
        standard: bool,
    ) -> list[str]:
        text = quality_lines(context.tf, bonus, self.lang, companions=context.companions)
        if bonus and context.act_skill:
            for number, extra in enumerate(
                record_list_field(context.gra_eff, "AdditionalStatSets"), 1
            ):
                if hidden_stat_set(extra):
                    continue
                local_tf = self._section_translation(
                    text_field(context.act_skill, "StatDescription"), number, context.tf
                )
                if local_tf is not context.tf:
                    # One stat can describe distinct effects in each tab
                    # (e.g. impact radius vs. cloud radius).
                    text.extend(
                        quality_lines(local_tf, bonus, self.lang, companions=context.companions)
                    )
        if not text and bonus and context.act_skill:
            # Shield Wall and Trinity define quality only in the
            # common gem dictionary, not the skill's stat sets.
            text = quality_lines(
                self.tc["gem_stat_descriptions.csd"],
                bonus,
                self.lang,
                companions=context.companions,
            )
        if not text and bonus and standard:
            text = quality_fallback(game_id(context.gra_eff), bonus, self.lang)
        return text

    def section_label(self, label: str) -> str:
        # Conditional supports can grant both an attack and a spell of the same name.
        def substitute(match: re.Match[str]) -> str:
            tags = self._index_for("GemTags.dat64", "Id").get(match[1])
            return parser.strip_keywords(text_field(tags.only(), "Name")) if tags else match[0]

        for key, kind in (("S", "spell"), ("A", "attack")):
            label = label.replace(f"[Matching|{key}]", f"<<support_context_{kind}>>")
        label = re.sub(r"(?<=\S)\((?=<<support_context_)", " (", label)
        return re.sub(r"<<support_context_(attack|spell)>>", substitute, label)

    def _section_translation(
        self, path: str | None, index: int, primary: TranslationFile
    ) -> TranslationFile:
        # Numbered stat sets follow source order, including hidden sets. Older
        # skills without separate descriptions reuse the primary dictionary.
        if not path or not path.endswith("/statset_0.csd") or not index:
            return primary
        candidate = f"{path.removesuffix('0.csd')}{index}.csd"
        try:
            return self.tc[candidate]
        except FileNotFoundError:
            return primary

    def stat_sections(
        self,
        effect: Row,
        gem_effect: Row | None,
        translation: TranslationFile,
        levels: Sequence[Row],
        primary_text: str,
        *,
        meta_tooltip: bool = False,
        commands: Mapping[Row, Row] | None = None,
        gem_title: str = "",
        translation_path: str | None = None,
        evidence: SectionEvidence | None = None,
    ) -> list[tuple[str, str, bool]]:
        additional_effects = (
            record_slots_field(gem_effect, "AdditionalGrantedEffects") if gem_effect else []
        )
        additional_stat_sets = record_slots_field(effect, "AdditionalStatSets")
        cleric_skill = bool(gem_title) and game_id(effect) == "SummonSkeletalClericsPlayer"
        if (
            not additional_stat_sets
            and not additional_effects
            and not commands
            and not cleric_skill
        ):
            return [("", primary_text, False)] if primary_text else []

        def label_for(stat_set: Row, default: str) -> str:
            label = record_field(stat_set, "Label")
            text = text_field(label, "Text") if label is not None else ""
            if not text:
                return default
            # A local label such as "Pulse" can belong to both the attack and
            # spell. Keep the client's context token for section_label to localize.
            if (
                gem_title
                and not _CONTEXT_SUFFIX.search(text)
                and (context := _CONTEXT_SUFFIX.search(default))
            ):
                return f"{text} {context[0]}"
            return text

        index = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")
        source_text = evidence.text if evidence is not None else None
        gem_levels: list[int] = []
        for row in levels:
            level = int_field(row, "GemLevel")
            if level is None:
                msg = "Expected integer in 'GemLevel'"
                raise TypeError(msg)
            gem_levels.append(level)
        if not gem_levels:
            return [("", primary_text, False)] if primary_text else []

        def local_rows(stat_set: Row, axis: Sequence[int] | None = None) -> list[Row | None]:
            target = gem_levels if axis is None else axis
            rows = level_axis(lookup_rows(index, stat_set), "GemLevel")
            if evidence is not None:
                evidence.check(stat_set, rows, target)
            return [rows.get(level) for level in target]

        duration = "base_skill_effect_duration"
        duration_sections: set[str] = set()

        def section(
            stat_set: Row,
            rows: Sequence[Row | None],
            inherited: Sequence[Mapping[str, StatNumber]],
            tf: TranslationFile,
            default_label: str,
            lead: Sequence[str] = (),
            parent_rows: Sequence[Row | None] = (),
            *,
            primary_child: bool = False,
        ) -> tuple[str, str] | None:
            tags, values = section_values(stat_set, rows, inherited)
            attack = bool_field(stat_set, "UseSetAttackMulti", default=False)
            if attack:
                # Unlike companion stats, inherited weapon damage and projectile
                # counts are visible properties of an independent attack hit.
                tags.extend(
                    key
                    for key in values
                    if key not in tags
                    and (
                        key.startswith(("main_hand_weapon_minimum_", "main_hand_weapon_maximum_"))
                        or key
                        in {
                            "base_number_of_projectiles",
                            "display_skill_hits_with_both_weapons_when_dual_wielding",
                            "active_skill_damage_+%_final_while_dual_wielding",
                            "active_skill_attack_speed_+%_final_while_dual_wielding",
                            "attack_speed_modifiers_apply_to_over_time_cost",
                        }
                    )
                )
            # A second spell hit inherits damage and other visible effects
            # unless the child explicitly ignores them (filtered in section_values).
            if any(k.startswith("spell_minimum_base_") for k in inherited[0]):
                tags.extend(k for k in values if k not in tags)
            # Some effects store duration on the parent, but define its
            # meaning only in a numbered child dictionary (Vine Arrow).
            inherited_duration = (
                primary_child
                and tf is not translation
                and not translation.describes(duration)
                and tf.describes(duration)
                and duration in values
                and duration
                not in {game_id(k) for k in record_list_field(stat_set, "IgnoredStats")}
                and all(row.get(duration) == values[duration] for row in inherited)
                and not any(row.get(duration) for row in level_values(stat_set, rows))
            )
            if inherited_duration and duration not in tags:
                tags.append(duration)
            translated = tf.get_translation(tags, values, lang=self.lang)
            lines = [
                line
                for _, line in sorted((m.translation.tf_index, m.text) for m in translated.matches)
                if line
            ]
            if (
                self.lang == "English"
                and "base_number_of_projectiles" in tags
                and values.get("base_number_of_projectiles") == 1
            ):
                lines.append("Fires 1 [Projectile]")
            if rows and rows[0] is not None and rows[-1] is not None and (attack or parent_rows):
                try:
                    strings = self._index_for("ClientStrings.dat64", "Id")
                except (KeyError, FileNotFoundError):
                    strings = None
                # UseSetAttackMulti governs inheritance. Independent hits can
                # also carry an explicit BaseMultiplier without setting it.
                if strings is not None:
                    first_row, last_row = rows[0], rows[-1]
                    if (
                        attack
                        or field(first_row, "BaseMultiplier")
                        or field(last_row, "BaseMultiplier")
                    ) and (damage := section_attack_damage(first_row, last_row, strings)):
                        lines.insert(0, damage)
                    if parent_rows and (
                        crit := section_critical_chance(rows, parent_rows, strings)
                    ):
                        lines.insert(0, crit)
            lines = [*lead, *lines]
            text = parser.process_keywords(self._format_lines(lines)) if lines else ""
            if source_text is not None and rows and all(row is not None for row in rows):
                source_text[game_id(stat_set)] = text
            if not text:
                return None
            if inherited_duration and any(
                m.translation.ids == [duration] and m.text and m.string and m.string.slots
                for m in translated.matches
            ):
                duration_sections.add(text)
            return label_for(stat_set, default_label), text

        primary_set = record_field(effect, "StatSet")
        if primary_set is None:
            msg = f"{game_id(effect)}: missing stat set"
            raise ValueError(msg)
        active = record_field(effect, "ActiveSkill") if meta_tooltip else None
        default = text_field(active, "DisplayedName") if active else gem_title
        if gem_title and bool_field(effect, "IsSupport") and self.lang == "English":
            default = "Support"
        primary_label = label_for(primary_set, default)
        if source_text is not None:
            source_text[game_id(primary_set)] = primary_text
        sections = [(primary_label, primary_text, False)] if primary_text else []
        inherited: list[dict[str, StatNumber]] = level_values(primary_set, levels)
        seen = {game_id(primary_set)}
        for index_number, extra in enumerate(additional_stat_sets, 1):
            if extra is None or hidden_stat_set(extra) or game_id(extra) in seen:
                continue
            seen.add(game_id(extra))
            local_tf = self._section_translation(translation_path, index_number, translation)
            if result := section(
                extra,
                local_rows(extra),
                inherited,
                local_tf,
                "",
                parent_rows=levels,
                primary_child=True,
            ):
                # An unnamed child can repeat a shared property verbatim
                # (Forge of the Molten One). Keep every named or distinct hit.
                if gem_title and not result[0] and result[1] in primary_text.split("<br>"):
                    continue
                sections.append((*result, False))

        # GemEffects indexes whole granted effects (primary = 0), not individual
        # stat sets. Keep empty slots so a hidden effect never shifts later IDs.
        groups: list[list[tuple[str, str, bool]]] = [sections]
        for granted in additional_effects:
            sections: list[tuple[str, str, bool]] = []
            groups.append(sections)
            if granted is None:
                continue
            parent = record_field(granted, "StatSet")
            if parent is None:
                continue
            active = record_field(granted, "ActiveSkill")
            tf = self.tc[text_field(active, "StatDescription")] if active else translation
            is_support = meta_tooltip and bool_field(granted, "IsSupport")
            if is_support:
                tf = self.tc["meta_gem_stat_descriptions.csd"]
            default_label = (
                "Support" if is_support else text_field(active, "DisplayedName") if active else ""
            )
            # Frozen Vortex's secondary skill still carries an internal prefix.
            # Only reuse a name corroborated by the public gem variant itself.
            if gem_title and default_label == f"[DNT-UNUSED] {gem_title}":
                default_label = gem_title
            axis = gem_levels
            # A support itself has one level, but its triggered active skill
            # may scale with the supported gem. Never extend fixed skills.
            if active and not bool_field(granted, "IsSupport") and bool_field(effect, "IsSupport"):
                available = level_axis(lookup_rows(index, parent), "GemLevel")
                own = legacy_level_keys(available)
                if evidence is not None and own:
                    # Check before a missing key truncates the copied progression.
                    last = max(key for key in available if 1 <= key <= _MAX_LEVEL)
                    evidence.check(parent, available, range(1, last + 1))
                if len(own) > 1:
                    axis = own[:20]
            parent_rows = local_rows(parent, axis)
            lead: list[str] = []
            if is_support:
                lead = self._additional_properties(granted, parent_rows, axis != gem_levels)
            elif (
                active and not bool_field(granted, "IsSupport") and granted not in (commands or {})
            ):
                main = record_field(effect, "ActiveSkill")
                lead = self._additional_properties(granted, parent_rows, axis != gem_levels, main)
                description = text_field(active, "Description")
                main_description = text_field(main, "Description") if main else ""
                if (
                    description
                    and (not main or description != main_description)
                    and not description.startswith("[DNT")
                ):
                    lead.append(description)
            extra_sets = record_slots_field(granted, "AdditionalStatSets")
            for index_number, stat_set in enumerate((parent, *extra_sets)):
                if stat_set is None or hidden_stat_set(stat_set) or game_id(stat_set) in seen:
                    continue
                seen.add(game_id(stat_set))
                group_base: list[dict[str, StatNumber]] = (
                    [{} for _ in axis] if stat_set == parent else level_values(parent, parent_rows)
                )
                path = text_field(active, "StatDescription") if active and not is_support else None
                local_tf = self._section_translation(path, index_number, tf)
                if result := section(
                    stat_set,
                    parent_rows if stat_set == parent else local_rows(stat_set, axis),
                    group_base,
                    local_tf,
                    default_label,
                    lead if stat_set == parent else (),
                    parent_rows if stat_set != parent else (),
                ):
                    sections.append((*result, is_support))

        order: list[int] = []
        if gem_title and gem_effect:
            order = [
                value
                for value in value_list(gem_effect, "GrantedEffectDisplayOrder")
                if isinstance(value, int) and not isinstance(value, bool)
            ]
        sections = display_sections(groups, order)

        # Skeletal Cleric acts autonomously. Its two skills belong to the
        # summoned monster, not to the player's command list.
        actions: list[tuple[Row | None, Row]] = list((commands or {}).items())
        if cleric_skill:
            monsters = self._index_for("MonsterVarieties.dat64", "Id")
            cleric = monsters.get(
                "Metadata/Monsters/Skeletons/PlayerSummoned/SkeletonClericPlayerSummoned_"
            )
            if cleric:
                abilities = {
                    str(game_id(e)): e
                    for e in record_list_field(cleric.only(), "GrantedEffects")
                    if e
                }
                actions.extend(
                    (None, abilities[name])
                    for name in ("ResurrectSkeletonClericMinion", "HealSkeletonClericMinion")
                    if name in abilities
                )
        if actions:
            strings = self._index_for("ClientStrings.dat64", "Id")
            timing = self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
            for command, action in actions:
                standalone = command == effect
                if command and not standalone:
                    owner = record_field(command, "StatSet")
                    if owner is None:
                        continue
                    command_rows = [row for row in local_rows(owner) if row is not None]
                    cost = effect_properties(
                        command,
                        lookup_rows(timing, command),
                        command_rows,
                        strings,
                        command=True,
                    )
                    if cost:
                        label = label_for(owner, "")
                        text = parser.process_keywords(self._format_lines(cost))
                        if sections and label and sections[-1][0] == label:
                            sections[-1] = (label, text + "<br>" + sections[-1][1], False)
                        else:
                            sections.append((label, text, False))

                active = record_field(action, "ActiveSkill")
                if active is None:
                    continue
                path = text_field(active, "StatDescription")
                tf = self.tc[path]
                parent = record_field(action, "StatSet")
                if parent is None:
                    continue
                parent_axis = level_axis(lookup_rows(index, parent), "GemLevel")
                action_sets = record_slots_field(action, "AdditionalStatSets")
                for number, owner in enumerate((parent, *action_sets)):
                    if owner is None or hidden_stat_set(owner):
                        continue
                    axis = level_axis(lookup_rows(index, owner), "GemLevel")
                    keys = sorted(key for key in axis if 1 <= key <= _MAX_LEVEL)
                    if not keys:
                        continue
                    if gem_levels[0] in keys:
                        keys = [key for key in keys if key >= gem_levels[0]]
                    if evidence is not None:
                        # A minion action can have its own fixed level. Only
                        # infer missing keys between its visible endpoints.
                        evidence.check(owner, axis, range(keys[0], keys[-1] + 1))
                    rows = [axis[key] for key in keys]
                    action_lead: list[str] = []
                    if not number:
                        description = text_field(active, "Description")
                        if not standalone and description:
                            action_lead.append(description)
                        action_lead.extend(
                            effect_properties(action, lookup_rows(timing, action), rows, strings)
                        )
                        if self.lang == "English" and (speed := self.projectile_speed(action)):
                            action_lead.append(f"Projectile Speed: {speed} metres per second")
                    action_base: list[dict[str, StatNumber]] = (
                        level_values(parent, [parent_axis.get(key) for key in keys])
                        if number
                        else [{} for _ in keys]
                    )
                    local_tf = self._section_translation(path, number, tf)
                    if result := section(
                        owner,
                        rows,
                        action_base,
                        local_tf,
                        text_field(active, "DisplayedName"),
                        action_lead,
                    ):
                        sections.append((*result, False))

        if evidence is not None and any(text in duration_sections for _, text, _ in sections):
            evidence.untranslated.discard(duration)

        if gem_title and len(sections) > 1 and not any(label for label, _, _ in sections):
            # Some effects (e.g. Void Illusion) are unnamed pieces of one skill.
            return [(gem_title, "<br>".join(text for _, text, _ in sections), False)]
        if len(sections) == 1 and sections[0][1] == primary_text:
            return [("", primary_text, False)]
        return sections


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
        if hold := evidence.standalone_hold():
            record.issues.append(hold)
