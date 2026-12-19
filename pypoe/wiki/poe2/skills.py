"""Render PoE 2 skills from the client effect and stat-set tables."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, TypedDict, TypeVar, cast

from typing_extensions import override

from pypoe.game.formats.dat import DatRecord, IndexMap, RelationColumns
from pypoe.game.formats.translations import (
    MissingIdentifierWarning,
    StatInput,
    StatNumber,
    TranslationFile,
)
from pypoe.game.simulation.poe2_formulas import gem_stat_requirement
from pypoe.support.diagnostics import Msg, console
from pypoe.support.options import validate_options
from pypoe.wiki.description_tags import strip_keywords
from pypoe.wiki.game_id import game_id
from pypoe.wiki.gem_constants import gem_name
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.minion_commands import command_target, is_command
from pypoe.wiki.poe2.skill_properties import (
    effect_properties,
    section_attack_damage,
    section_critical_chance,
)
from pypoe.wiki.poe2.skill_stats import (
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
    quality_fallback,
    quality_lines,
    record_field,
    record_list_field,
    record_slots_field,
    section_values,
    text_field,
    value_list,
)
from pypoe.wiki.skill_effects import SkillBuilder, SkillProjection
from pypoe.wiki.skill_progression import SkillLevel, SkillProgression, StatBlock, skill_progression

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.model import Record

_CONTEXT_SUFFIX = re.compile(r"\((?:<<support_context_(?:attack|spell)>>|\[Matching\|[AS]\])\)$")
_PERCENT = 100
_MAX_LEVEL = 20
_META_GEM_TYPE = 2
_QUALITY_BREAKPOINT = 1000
_DURATION = "base_skill_effect_duration"

__all__ = [
    "SectionEvidence",
    "SkillParser",
    "SkillParserShared",
    "UntranslatedSkillStatWarning",
    "display_sections",
    "parser",
]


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


@dataclass(frozen=True, slots=True)
class _SkillOptions:
    msg_name: str | None = None
    skill_gem: Row | None = None
    gem_effect: Row | None = None
    evidence: SectionEvidence | None = None


class _SkillOptionKeys(TypedDict, total=False):
    msg_name: str | None
    skill_gem: Row | None
    gem_effect: Row | None
    evidence: SectionEvidence | None


def _skill_options(options: Mapping[str, object]) -> _SkillOptions:
    validate_options("skill", options, _SkillOptionKeys)
    return _SkillOptions(
        msg_name=cast("str | None", options.get("msg_name")),
        skill_gem=cast("Row | None", options.get("skill_gem")),
        gem_effect=cast("Row | None", options.get("gem_effect")),
        evidence=cast("SectionEvidence | None", options.get("evidence")),
    )


@dataclass(slots=True)
class _SkillContext:
    gra_eff: Row
    infobox: dict[str, object]
    parsed_args: BuilderOptions | None
    options: _SkillOptions
    msg_name: str = ""
    stat_set: Row = dataclass_field(init=False)
    source: SkillLevels = dataclass_field(init=False)
    levels: list[SkillLevel] = dataclass_field(init=False)
    gem_item: bool = dataclass_field(init=False)
    act_skill: Row | None = dataclass_field(init=False)
    tf: TranslationFile = dataclass_field(init=False)
    commands: dict[Row, Row] = dataclass_field(init=False)
    display: Row | None = dataclass_field(init=False)
    is_support: bool = dataclass_field(init=False)
    scaled_support: bool = dataclass_field(init=False)
    max_level: int = dataclass_field(init=False)
    first: int = dataclass_field(init=False)


@dataclass(frozen=True, slots=True)
class _SectionOptions:
    meta_tooltip: bool = False
    commands: Mapping[Row, Row] | None = None
    gem_title: str = ""
    translation_path: str | None = None
    evidence: SectionEvidence | None = None


class _SectionOptionKeys(TypedDict, total=False):
    meta_tooltip: bool
    commands: Mapping[Row, Row] | None
    gem_title: str
    translation_path: str | None
    evidence: SectionEvidence | None


def _section_options(options: Mapping[str, object]) -> _SectionOptions:
    validate_options("stat_sections", options, _SectionOptionKeys)
    return _SectionOptions(
        meta_tooltip=bool(options.get("meta_tooltip", False)),
        commands=cast("Mapping[Row, Row] | None", options.get("commands")),
        gem_title=cast("str", options.get("gem_title", "")),
        translation_path=cast("str | None", options.get("translation_path")),
        evidence=cast("SectionEvidence | None", options.get("evidence")),
    )


@dataclass(slots=True)
class _SectionContext:
    effect: Row
    gem_effect: Row | None
    translation: TranslationFile
    levels: Sequence[Row]
    primary_text: str
    options: _SectionOptions
    additional_effects: list[Row | None] = dataclass_field(default_factory=list)
    additional_stat_sets: list[Row | None] = dataclass_field(default_factory=list)
    cleric_skill: bool = False
    gem_levels: list[int] = dataclass_field(default_factory=list)
    index: IndexMap = dataclass_field(init=False)
    source_text: dict[str, str] | None = None
    duration_sections: set[str] = dataclass_field(default_factory=set)
    seen: set[str] = dataclass_field(default_factory=set)


@dataclass(slots=True)
class _StatSectionRequest:
    stat_set: Row
    rows: Sequence[Row | None]
    inherited: Sequence[Mapping[str, StatNumber]]
    tf: TranslationFile
    default_label: str
    lead: Sequence[str] = ()
    parent_rows: Sequence[Row | None] = ()
    primary_child: bool = False
    tags: list[str] = dataclass_field(default_factory=list)
    values: dict[str, StatInput] = dataclass_field(default_factory=dict)
    attack: bool = False
    inherited_duration: bool = False
    duration_translated: bool = False


@dataclass(frozen=True, slots=True)
class _GrantedRule:
    parent: Row
    active: Row | None
    tf: TranslationFile
    is_support: bool
    default_label: str


@dataclass(frozen=True, slots=True)
class _ActionIndexes:
    strings: IndexMap
    timing: IndexMap


@dataclass(slots=True)
class _ActionSkill:
    action: Row
    active: Row
    parent: Row
    parent_axis: dict[int, Row]
    tf: TranslationFile
    path: str
    indexes: _ActionIndexes
    standalone: bool


class SkillParserShared(SkillProjection, parser.BaseParser):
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
        if prefix and block.lines:
            fields[prefix + "stat_text"] = strip_keywords(self._format_lines(block.lines))
        self._write_stats(fields, block.values, prefix or "static_")

    def skill(
        self,
        gra_eff: Row,
        infobox: dict[str, object],
        parsed_args: BuilderOptions | None,
        **options: object,
    ) -> None:
        ctx = _SkillContext(gra_eff, infobox, parsed_args, _skill_options(options))
        self._skill_run(ctx)

    def _skill_run(self, ctx: _SkillContext) -> None:
        self._skill_prepare(ctx)
        self._skill_header(ctx)
        self._skill_requirements(ctx)
        self._skill_effect_fields(ctx)
        self._skill_quality(ctx)
        if not ctx.levels:
            self._skill_warn(
                ctx, f"{ctx.msg_name}: no primary stat-set level 1; exporting without progression."
            )
            return
        self._skill_progression(ctx)

    @staticmethod
    def _skill_warn(ctx: _SkillContext, message: str) -> None:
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

    def _skill_prepare(self, ctx: _SkillContext) -> None:
        options = ctx.options
        ctx.msg_name = options.msg_name if options.msg_name is not None else game_id(ctx.gra_eff)
        stat_set = record_field(ctx.gra_eff, "StatSet")
        if stat_set is None:
            raise ValueError(f"{ctx.msg_name}: missing primary stat set")
        ctx.stat_set = stat_set
        ctx.gem_item = options.gem_effect is not None
        ctx.source = SkillLevels(self._index_for, ctx.gra_eff, options.skill_gem)
        ctx.levels = ctx.source.projection()
        if not ctx.levels and not ctx.gem_item:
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

    def _skill_translation(self, ctx: _SkillContext) -> TranslationFile:
        act_skill = ctx.act_skill
        if not act_skill:
            return self.tc["gem_stat_descriptions.csd"]
        tf = self.tc[text_field(act_skill, "StatDescription")]
        icon = text_field(act_skill, "Icon_DDSFile")
        parsed_args = ctx.parsed_args
        if parsed_args is not None and parsed_args.store_images and icon:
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

    def _skill_commands(self, ctx: _SkillContext) -> dict[Row, Row]:
        commands: dict[Row, Row] = {}
        gem_effect = ctx.options.gem_effect
        if gem_effect is not None:
            effects = (ctx.gra_eff, *record_list_field(gem_effect, "AdditionalGrantedEffects"))
            for granted in effects:
                if granted and is_command(granted) and (action := command_target(self.rr, granted)):
                    commands[granted] = action
        return commands

    @staticmethod
    def _skill_header(ctx: _SkillContext) -> None:
        display = ctx.display
        if display:
            description = text_field(display, "Description")
            if description:
                ctx.infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(description.splitlines())
                )
            displayed = text_field(display, "DisplayedName")
            if displayed:
                ctx.infobox["active_skill_name"] = (
                    gem_name(displayed) if ctx.gem_item else displayed
                )

    def _skill_requirements(self, ctx: _SkillContext) -> None:
        requirements = record_field(ctx.act_skill, "WeaponRequirements") if ctx.act_skill else None
        if not ctx.act_skill or not requirements:
            return
        classes = record_list_field(requirements, "WieldableClasses")
        ctx.infobox["item_class_id_restriction"] = ", ".join(
            game_id(record_field(wc, "ItemClass")) for wc in classes
        )
        requirement_string = record_field(requirements, "String")
        equipment = (
            text_field(requirement_string, "Text")
            if requirement_string
            else self._skill_equipment(classes)
        )
        ctx.infobox["equipment_requirement"] = parser.process_keywords(equipment)

    def _skill_equipment(self, classes: Sequence[Row]) -> str:
        categories: list[str] = []
        item_classes = [record_field(wc, "ItemClass") for wc in classes]
        for item_class in sorted((row for row in item_classes if row is not None), key=_rowid):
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
        return ", ".join(categories)

    def _skill_effect_fields(self, ctx: _SkillContext) -> None:
        infobox = ctx.infobox
        infobox["skill_id"] = game_id(ctx.gra_eff)
        if ctx.gem_item and (speed := self.projectile_speed(ctx.gra_eff)):
            infobox["projectile_speed"] = speed
        ctx.is_support = bool_field(ctx.gra_eff, "IsSupport")
        if ctx.is_support:
            infobox["is_support"] = True
            self._skill_support_reservation(ctx)
        else:
            infobox["cast_time"] = number_field(ctx.gra_eff, "CastTime") / 1000
        cost_types = record_list_field(ctx.gra_eff, "CostTypes")
        if cost_types:
            infobox["static_cost_types"] = ",".join(game_id(ct) for ct in cost_types)

    @staticmethod
    def _skill_support_reservation(ctx: _SkillContext) -> None:
        if not ctx.gem_item:
            return
        level = ctx.source.timing.get(1)
        if level is None:
            return
        multiplier = int_field(level, "ReservationMultiplier", 0)
        if multiplier and multiplier != _PERCENT:
            ctx.infobox["reservation_multiplier"] = multiplier

    def _skill_quality(self, ctx: _SkillContext) -> None:
        levels = ctx.levels
        ctx.scaled_support = ctx.gem_item and ctx.is_support and len(levels) >= _MAX_LEVEL
        limit = 1 if ctx.gem_item and ctx.is_support and not ctx.scaled_support else _MAX_LEVEL
        ctx.max_level = min(limit, len(levels))
        ctx.first = 0
        skill_gem = ctx.options.skill_gem
        if not ctx.source.fixed and ctx.gem_item and skill_gem is not None and not ctx.is_support:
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

    def _skill_extra_quality(self, ctx: _SkillContext, gem_effect: Row) -> None:
        infobox = ctx.infobox
        key = "quality_type1_stat_text"
        existing = infobox.get(key)
        bonuses = existing.split("<br>") if isinstance(existing, str) and existing else []
        extras = (
            *record_list_field(gem_effect, "AdditionalGrantedEffects"),
            *ctx.commands.values(),
        )
        for extra in extras:
            if not extra:
                continue
            owner = record_field(extra, "ActiveSkill")
            path = (
                text_field(owner, "StatDescription") if owner else "meta_gem_stat_descriptions.csd"
            )
            secondary: dict[str, object] = {}
            self.write_quality(secondary, extra, self.tc[path], owner)
            secondary_value = secondary.get(key)
            if isinstance(secondary_value, str) and secondary_value:
                bonuses.extend(secondary_value.split("<br>"))
        if bonuses:
            infobox[key] = "<br>".join(dict.fromkeys(bonuses))

    def _skill_progression(self, ctx: _SkillContext) -> None:
        if ctx.source.fixed and ctx.source.fixed != 1:
            ctx.infobox["gem_fixed_level"] = ctx.source.fixed
        progression = self._skill_progression_data(ctx)
        summary = progression.summary
        self._write_block(ctx.infobox, summary, support=ctx.is_support)
        body = self._skill_body(ctx, summary)
        primary_text = parser.process_keywords(body)
        sections = self._skill_sections(ctx, primary_text)
        self._skill_write_sections(ctx, sections)
        self._skill_write_levels(ctx, progression.levels)

    def _skill_progression_data(self, ctx: _SkillContext) -> SkillProgression:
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

    def _skill_body(self, ctx: _SkillContext, summary: StatBlock) -> str:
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
        if ctx.scaled_support:
            try:
                hint = self._index_for("ClientStrings.dat64", "Id").get(
                    "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent"
                )
            except (KeyError, FileNotFoundError):
                hint = None
            if hint:
                body = "<br>".join(filter(None, (text_field(hint.only(), "Text"), body)))
        return body

    def _skill_sections(self, ctx: _SkillContext, primary_text: str) -> list[tuple[str, str, bool]]:
        skill_gem = ctx.options.skill_gem
        meta_tooltip = (
            ctx.gem_item
            and skill_gem is not None
            and int_field(skill_gem, "GemType", 0) == _META_GEM_TYPE
        )
        gem_effect = ctx.options.gem_effect
        gem_title = text_field(gem_effect, "Name") if ctx.gem_item and gem_effect else ""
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
            if ctx.act_skill
            else None,
            evidence=ctx.options.evidence,
        )

    def _skill_write_sections(
        self, ctx: _SkillContext, sections: Sequence[tuple[str, str, bool]]
    ) -> None:
        if ctx.gem_item:
            for i, (raw_label, text, section_support) in enumerate(sections, 1):
                label = raw_label
                if label and not parser.visible_name(label):
                    self._skill_warn(ctx, f"Client marks section {i} label as internal: {label}")
                    label = ""
                if label:
                    ctx.infobox[f"skill_section{i}_name"] = self.section_label(label)
                if section_support:
                    ctx.infobox[f"skill_section{i}_kind"] = "support"
                ctx.infobox[f"skill_section{i}_text"] = text.replace("<br>", "\n")
        else:
            ctx.infobox["stat_text"] = self._format_lines(
                f"'''{label}'''<br>{text}" if label else text for label, text, _ in sections
            )

    def _skill_write_levels(
        self, ctx: _SkillContext, levels: Sequence[tuple[SkillLevel, StatBlock]]
    ) -> None:
        for row, block in levels[:20]:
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
        ctx: _SkillContext, skill_gem: Row, requirement: Row, prefix: str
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
            if attr_value:
                ctx.infobox[prefix + requirement_field] = gem_stat_requirement(
                    required_level, attr_value
                )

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
                    raise ValueError(
                        f"{game_id(gra_eff)}: ambiguous quality Stats {sorted(overlap)}"
                    )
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
        **options: object,
    ) -> list[tuple[str, str, bool]]:
        ctx = _SectionContext(
            effect,
            gem_effect,
            translation,
            levels,
            primary_text,
            _section_options(options),
        )
        return self._stat_sections_run(ctx)

    def _stat_sections_run(self, ctx: _SectionContext) -> list[tuple[str, str, bool]]:
        self._stat_initialize(ctx)
        if not self._stat_needs_sections(ctx):
            return self._stat_flat(ctx)
        if not self._stat_levels(ctx):
            return self._stat_flat(ctx)
        sections = self._stat_primary_sections(ctx)
        groups = [sections]
        groups.extend(self._stat_granted_group(ctx, granted) for granted in ctx.additional_effects)
        ordered = display_sections(groups, self._stat_display_order(ctx))
        self._stat_action_sections(ctx, ordered)
        return self._stat_finish(ctx, ordered)

    @staticmethod
    def _stat_initialize(ctx: _SectionContext) -> None:
        ctx.additional_effects = (
            record_slots_field(ctx.gem_effect, "AdditionalGrantedEffects") if ctx.gem_effect else []
        )
        ctx.additional_stat_sets = record_slots_field(ctx.effect, "AdditionalStatSets")
        ctx.cleric_skill = (
            bool(ctx.options.gem_title) and game_id(ctx.effect) == "SummonSkeletalClericsPlayer"
        )

    @staticmethod
    def _stat_needs_sections(ctx: _SectionContext) -> bool:
        return bool(
            ctx.additional_stat_sets
            or ctx.additional_effects
            or ctx.options.commands
            or ctx.cleric_skill
        )

    @staticmethod
    def _stat_flat(ctx: _SectionContext) -> list[tuple[str, str, bool]]:
        return [("", ctx.primary_text, False)] if ctx.primary_text else []

    def _stat_levels(self, ctx: _SectionContext) -> bool:
        ctx.index = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")
        evidence = ctx.options.evidence
        ctx.source_text = evidence.text if evidence is not None else None
        gem_levels: list[int] = []
        for row in ctx.levels:
            level = int_field(row, "GemLevel")
            if level is None:
                raise TypeError("Expected integer in 'GemLevel'")
            gem_levels.append(level)
        ctx.gem_levels = gem_levels
        return bool(gem_levels)

    @staticmethod
    def _stat_label(ctx: _SectionContext, stat_set: Row, default: str) -> str:
        label = record_field(stat_set, "Label")
        text = text_field(label, "Text") if label is not None else ""
        if not text:
            return default
        # A local label such as "Pulse" can belong to both the attack and
        # spell. Keep the client's context token for section_label to localize.
        if (
            ctx.options.gem_title
            and not _CONTEXT_SUFFIX.search(text)
            and (context := _CONTEXT_SUFFIX.search(default))
        ):
            return f"{text} {context[0]}"
        return text

    @staticmethod
    def _stat_local_rows(
        ctx: _SectionContext, stat_set: Row, axis: Sequence[int] | None = None
    ) -> list[Row | None]:
        target = ctx.gem_levels if axis is None else axis
        rows = level_axis(lookup_rows(ctx.index, stat_set), "GemLevel")
        evidence = ctx.options.evidence
        if evidence is not None:
            evidence.check(stat_set, rows, target)
        return [rows.get(level) for level in target]

    @staticmethod
    def _stat_section_tags(ctx: _SectionContext, request: _StatSectionRequest) -> None:
        tags, values = section_values(request.stat_set, request.rows, request.inherited)
        attack = bool_field(request.stat_set, "UseSetAttackMulti", default=False)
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
        if any(k.startswith("spell_minimum_base_") for k in request.inherited[0]):
            tags.extend(k for k in values if k not in tags)
        # Some effects store duration on the parent, but define its
        # meaning only in a numbered child dictionary (Vine Arrow).
        inherited_duration = (
            request.primary_child
            and request.tf is not ctx.translation
            and not ctx.translation.describes(_DURATION)
            and request.tf.describes(_DURATION)
            and _DURATION in values
            and _DURATION
            not in {game_id(k) for k in record_list_field(request.stat_set, "IgnoredStats")}
            and all(row.get(_DURATION) == values[_DURATION] for row in request.inherited)
            and not any(row.get(_DURATION) for row in level_values(request.stat_set, request.rows))
        )
        if inherited_duration and _DURATION not in tags:
            tags.append(_DURATION)
        request.tags = tags
        request.values = values
        request.attack = attack
        request.inherited_duration = inherited_duration
        request.duration_translated = False

    def _stat_section_lines(self, request: _StatSectionRequest) -> list[str]:
        translated = request.tf.get_translation(request.tags, request.values, lang=self.lang)
        lines = [
            line
            for _, line in sorted((m.translation.tf_index, m.text) for m in translated.matches)
            if line
        ]
        if (
            self.lang == "English"
            and "base_number_of_projectiles" in request.tags
            and request.values.get("base_number_of_projectiles") == 1
        ):
            lines.append("Fires 1 [Projectile]")
        request.duration_translated = request.inherited_duration and any(
            m.translation.ids == [_DURATION] and m.text and m.string and m.string.slots
            for m in translated.matches
        )
        self._stat_prepend_hit_lines(request, lines)
        return lines

    def _stat_prepend_hit_lines(self, request: _StatSectionRequest, lines: list[str]) -> None:
        if not request.rows or not (request.attack or request.parent_rows):
            return
        first_row, last_row = request.rows[0], request.rows[-1]
        if first_row is None or last_row is None:
            return
        try:
            strings = self._index_for("ClientStrings.dat64", "Id")
        except (KeyError, FileNotFoundError):
            return
        # UseSetAttackMulti governs inheritance. Independent hits can
        # also carry an explicit BaseMultiplier without setting it.
        if (
            request.attack
            or field(first_row, "BaseMultiplier")
            or field(last_row, "BaseMultiplier")
        ) and (damage := section_attack_damage(first_row, last_row, strings)):
            lines.insert(0, damage)
        if request.parent_rows and (
            crit := section_critical_chance(request.rows, request.parent_rows, strings)
        ):
            lines.insert(0, crit)

    def _stat_section(
        self, ctx: _SectionContext, request: _StatSectionRequest
    ) -> tuple[str, str] | None:
        self._stat_section_tags(ctx, request)
        lines = self._stat_section_lines(request)
        lines = [*request.lead, *lines]
        text = parser.process_keywords(self._format_lines(lines)) if lines else ""
        if (
            ctx.source_text is not None
            and request.rows
            and all(row is not None for row in request.rows)
        ):
            ctx.source_text[game_id(request.stat_set)] = text
        if not text:
            return None
        if request.duration_translated:
            ctx.duration_sections.add(text)
        return self._stat_label(ctx, request.stat_set, request.default_label), text

    def _stat_primary_label(self, ctx: _SectionContext, primary_set: Row) -> str:
        active = record_field(ctx.effect, "ActiveSkill") if ctx.options.meta_tooltip else None
        default = text_field(active, "DisplayedName") if active else ctx.options.gem_title
        if ctx.options.gem_title and bool_field(ctx.effect, "IsSupport") and self.lang == "English":
            default = "Support"
        return self._stat_label(ctx, primary_set, default)

    def _stat_primary_sections(self, ctx: _SectionContext) -> list[tuple[str, str, bool]]:
        primary_set = record_field(ctx.effect, "StatSet")
        if primary_set is None:
            raise ValueError(f"{game_id(ctx.effect)}: missing stat set")
        primary_label = self._stat_primary_label(ctx, primary_set)
        if ctx.source_text is not None:
            ctx.source_text[game_id(primary_set)] = ctx.primary_text
        sections = [(primary_label, ctx.primary_text, False)] if ctx.primary_text else []
        inherited = level_values(primary_set, ctx.levels)
        ctx.seen = {game_id(primary_set)}
        self._stat_child_sections(ctx, sections, inherited)
        return sections

    def _stat_child_sections(
        self,
        ctx: _SectionContext,
        sections: list[tuple[str, str, bool]],
        inherited: Sequence[Mapping[str, StatNumber]],
    ) -> None:
        translation_path = ctx.options.translation_path
        for index_number, extra in enumerate(ctx.additional_stat_sets, 1):
            if extra is None or hidden_stat_set(extra) or game_id(extra) in ctx.seen:
                continue
            ctx.seen.add(game_id(extra))
            local_tf = self._section_translation(translation_path, index_number, ctx.translation)
            request = _StatSectionRequest(
                extra,
                self._stat_local_rows(ctx, extra),
                inherited,
                local_tf,
                "",
                parent_rows=ctx.levels,
                primary_child=True,
            )
            result = self._stat_section(ctx, request)
            if result is None:
                continue
            # An unnamed child can repeat a shared property verbatim
            # (Forge of the Molten One). Keep every named or distinct hit.
            if (
                ctx.options.gem_title
                and not result[0]
                and result[1] in ctx.primary_text.split("<br>")
            ):
                continue
            sections.append((*result, False))

    @staticmethod
    def _stat_granted_default(ctx: _SectionContext, active: Row | None, *, is_support: bool) -> str:
        default_label = (
            "Support" if is_support else text_field(active, "DisplayedName") if active else ""
        )
        gem_title = ctx.options.gem_title
        # Frozen Vortex's secondary skill still carries an internal prefix.
        # Only reuse a name corroborated by the public gem variant itself.
        if gem_title and default_label == f"[DNT-UNUSED] {gem_title}":
            default_label = gem_title
        return default_label

    def _stat_granted_setup(self, ctx: _SectionContext, granted: Row) -> _GrantedRule | None:
        parent = record_field(granted, "StatSet")
        if parent is None:
            return None
        active = record_field(granted, "ActiveSkill")
        tf = self.tc[text_field(active, "StatDescription")] if active else ctx.translation
        is_support = ctx.options.meta_tooltip and bool_field(granted, "IsSupport")
        if is_support:
            tf = self.tc["meta_gem_stat_descriptions.csd"]
        default_label = self._stat_granted_default(ctx, active, is_support=is_support)
        return _GrantedRule(parent, active, tf, is_support, default_label)

    @staticmethod
    def _stat_effect_axis(ctx: _SectionContext, granted: Row, rule: _GrantedRule) -> list[int]:
        axis = ctx.gem_levels
        # A support itself has one level, but its triggered active skill
        # may scale with the supported gem. Never extend fixed skills.
        if (
            rule.active
            and not bool_field(granted, "IsSupport")
            and bool_field(ctx.effect, "IsSupport")
        ):
            available = level_axis(lookup_rows(ctx.index, rule.parent), "GemLevel")
            own = legacy_level_keys(available)
            evidence = ctx.options.evidence
            if evidence is not None and own:
                # Check before a missing key truncates the copied progression.
                last = max(key for key in available if 1 <= key <= _MAX_LEVEL)
                evidence.check(rule.parent, available, range(1, last + 1))
            if len(own) > 1:
                axis = own[:20]
        return axis

    def _stat_effect_lead(
        self,
        ctx: _SectionContext,
        rule: _GrantedRule,
        granted: Row,
        parent_rows: Sequence[Row | None],
        *,
        axis_changed: bool,
    ) -> list[str]:
        if rule.is_support:
            return self._additional_properties(granted, parent_rows, axis_changed)
        if (
            not rule.active
            or bool_field(granted, "IsSupport")
            or granted in (ctx.options.commands or {})
        ):
            return []
        main = record_field(ctx.effect, "ActiveSkill")
        lead = self._additional_properties(granted, parent_rows, axis_changed, main)
        description = text_field(rule.active, "Description")
        main_description = text_field(main, "Description") if main else ""
        if (
            description
            and (not main or description != main_description)
            and not description.startswith("[DNT")
        ):
            lead.append(description)
        return lead

    def _stat_granted_group(
        self, ctx: _SectionContext, granted: Row | None
    ) -> list[tuple[str, str, bool]]:
        if granted is None:
            return []
        rule = self._stat_granted_setup(ctx, granted)
        if rule is None:
            return []
        axis = self._stat_effect_axis(ctx, granted, rule)
        parent_rows = self._stat_local_rows(ctx, rule.parent, axis)
        lead = self._stat_effect_lead(
            ctx, rule, granted, parent_rows, axis_changed=axis != ctx.gem_levels
        )
        extra_sets = record_slots_field(granted, "AdditionalStatSets")
        group: list[tuple[str, str, bool]] = []
        for index_number, stat_set in enumerate((rule.parent, *extra_sets)):
            if stat_set is None or hidden_stat_set(stat_set) or game_id(stat_set) in ctx.seen:
                continue
            ctx.seen.add(game_id(stat_set))
            group_base: list[dict[str, StatNumber]] = (
                [{} for _ in axis]
                if stat_set == rule.parent
                else level_values(rule.parent, parent_rows)
            )
            path = (
                text_field(rule.active, "StatDescription")
                if rule.active and not rule.is_support
                else None
            )
            local_tf = self._section_translation(path, index_number, rule.tf)
            rows = (
                parent_rows
                if stat_set == rule.parent
                else self._stat_local_rows(ctx, stat_set, axis)
            )
            request = _StatSectionRequest(
                stat_set,
                rows,
                group_base,
                local_tf,
                rule.default_label,
                lead if stat_set == rule.parent else (),
                parent_rows if stat_set != rule.parent else (),
            )
            result = self._stat_section(ctx, request)
            if result:
                group.append((*result, rule.is_support))
        return group

    @staticmethod
    def _stat_display_order(ctx: _SectionContext) -> list[int]:
        if not (ctx.options.gem_title and ctx.gem_effect):
            return []
        return [
            value
            for value in value_list(ctx.gem_effect, "GrantedEffectDisplayOrder")
            if isinstance(value, int) and not isinstance(value, bool)
        ]

    def _stat_actions(self, ctx: _SectionContext) -> list[tuple[Row | None, Row]]:
        actions: list[tuple[Row | None, Row]] = list((ctx.options.commands or {}).items())
        # Skeletal Cleric acts autonomously. Its two skills belong to the
        # summoned monster, not to the player's command list.
        if ctx.cleric_skill:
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
        return actions

    def _stat_action_sections(
        self, ctx: _SectionContext, sections: list[tuple[str, str, bool]]
    ) -> None:
        actions = self._stat_actions(ctx)
        if not actions:
            return
        indexes = _ActionIndexes(
            self._index_for("ClientStrings.dat64", "Id"),
            self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect"),
        )
        for command, action in actions:
            self._stat_action_cost(ctx, sections, command, indexes)
            self._stat_action_skill(
                ctx, sections, action, indexes, standalone=command == ctx.effect
            )

    def _stat_action_cost(
        self,
        ctx: _SectionContext,
        sections: list[tuple[str, str, bool]],
        command: Row | None,
        indexes: _ActionIndexes,
    ) -> None:
        if not command or command == ctx.effect:
            return
        owner = record_field(command, "StatSet")
        if owner is None:
            return
        command_rows = [row for row in self._stat_local_rows(ctx, owner) if row is not None]
        cost = effect_properties(
            command,
            lookup_rows(indexes.timing, command),
            command_rows,
            indexes.strings,
            command=True,
        )
        if not cost:
            return
        label = self._stat_label(ctx, owner, "")
        text = parser.process_keywords(self._format_lines(cost))
        if sections and label and sections[-1][0] == label:
            sections[-1] = (label, text + "<br>" + sections[-1][1], False)
        else:
            sections.append((label, text, False))

    def _stat_action_skill(
        self,
        ctx: _SectionContext,
        sections: list[tuple[str, str, bool]],
        action: Row,
        indexes: _ActionIndexes,
        *,
        standalone: bool,
    ) -> None:
        active = record_field(action, "ActiveSkill")
        if active is None:
            return
        path = text_field(active, "StatDescription")
        tf = self.tc[path]
        parent = record_field(action, "StatSet")
        if parent is None:
            return
        parent_axis = level_axis(lookup_rows(ctx.index, parent), "GemLevel")
        state = _ActionSkill(action, active, parent, parent_axis, tf, path, indexes, standalone)
        self._stat_action_sets(ctx, sections, state)

    def _stat_action_sets(
        self,
        ctx: _SectionContext,
        sections: list[tuple[str, str, bool]],
        state: _ActionSkill,
    ) -> None:
        action_sets = record_slots_field(state.action, "AdditionalStatSets")
        for number, owner in enumerate((state.parent, *action_sets)):
            self._stat_action_owner(ctx, sections, state, owner, number)

    def _stat_action_owner(
        self,
        ctx: _SectionContext,
        sections: list[tuple[str, str, bool]],
        state: _ActionSkill,
        owner: Row | None,
        number: int,
    ) -> None:
        if owner is None or hidden_stat_set(owner):
            return
        axis = level_axis(lookup_rows(ctx.index, owner), "GemLevel")
        keys = sorted(key for key in axis if 1 <= key <= _MAX_LEVEL)
        if not keys:
            return
        if ctx.gem_levels[0] in keys:
            keys = [key for key in keys if key >= ctx.gem_levels[0]]
        evidence = ctx.options.evidence
        if evidence is not None:
            # A minion action can have its own fixed level. Only
            # infer missing keys between its visible endpoints.
            evidence.check(owner, axis, range(keys[0], keys[-1] + 1))
        rows = [axis[key] for key in keys]
        action_lead = self._stat_action_lead(state, number, rows)
        action_base: list[dict[str, StatNumber]] = (
            level_values(state.parent, [state.parent_axis.get(key) for key in keys])
            if number
            else [{} for _ in keys]
        )
        local_tf = self._section_translation(state.path, number, state.tf)
        result = self._stat_section(
            ctx,
            _StatSectionRequest(
                owner,
                rows,
                action_base,
                local_tf,
                text_field(state.active, "DisplayedName"),
                action_lead,
            ),
        )
        if result:
            sections.append((*result, False))

    def _stat_action_lead(
        self,
        state: _ActionSkill,
        number: int,
        rows: Sequence[Row],
    ) -> list[str]:
        if number:
            return []
        lead: list[str] = []
        if not state.standalone:
            description = text_field(state.active, "Description")
            if description:
                lead.append(description)
        lead.extend(
            effect_properties(
                state.action,
                lookup_rows(state.indexes.timing, state.action),
                rows,
                state.indexes.strings,
            )
        )
        if self.lang == "English" and (speed := self.projectile_speed(state.action)):
            lead.append(f"Projectile Speed: {speed} metres per second")
        return lead

    @staticmethod
    def _stat_finish(
        ctx: _SectionContext, sections: list[tuple[str, str, bool]]
    ) -> list[tuple[str, str, bool]]:
        evidence = ctx.options.evidence
        if evidence is not None and any(text in ctx.duration_sections for _, text, _ in sections):
            evidence.untranslated.discard(_DURATION)
        if (
            ctx.options.gem_title
            and len(sections) > 1
            and not any(label for label, _, _ in sections)
        ):
            # Some effects (e.g. Void Illusion) are unnamed pieces of one skill.
            return [
                (
                    ctx.options.gem_title,
                    "<br>".join(text for _, text, _ in sections),
                    False,
                )
            ]
        if len(sections) == 1 and sections[0][1] == ctx.primary_text:
            return [("", ctx.primary_text, False)]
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
