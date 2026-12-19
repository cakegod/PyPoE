"""Shared data model and option records for PoE 2 skill rendering."""

from __future__ import annotations

import re
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import TYPE_CHECKING, TypedDict, TypeVar, cast

from pypoe.game.formats.dat import DatRecord, IndexMap
from pypoe.game.formats.translations import (
    MissingIdentifierWarning,
    StatInput,
    StatNumber,
    TranslationFile,
)
from pypoe.support.options import validate_options
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.skill_stats import Row, SkillLevels, hidden_stat_set

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.skill_progression import SkillLevel

CONTEXT_SUFFIX = re.compile(r"\((?:<<support_context_(?:attack|spell)>>|\[Matching\|[AS]\])\)$")
PERCENT = 100
MAX_LEVEL = 20
META_GEM_TYPE = 2
QUALITY_BREAKPOINT = 1000
DURATION = "base_skill_effect_duration"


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
class QualityContext:
    gra_eff: Row
    tf: TranslationFile
    act_skill: Row | None
    companions: Mapping[str, StatInput]


@dataclass(frozen=True, slots=True)
class SkillOptions:
    msg_name: str | None = None
    skill_gem: Row | None = None
    gem_effect: Row | None = None
    evidence: SectionEvidence | None = None


class SkillOptionKeys(TypedDict, total=False):
    msg_name: str | None
    skill_gem: Row | None
    gem_effect: Row | None
    evidence: SectionEvidence | None


def skill_options(options: Mapping[str, object]) -> SkillOptions:
    validate_options("skill", options, SkillOptionKeys)
    return SkillOptions(
        msg_name=cast("str | None", options.get("msg_name")),
        skill_gem=cast("Row | None", options.get("skill_gem")),
        gem_effect=cast("Row | None", options.get("gem_effect")),
        evidence=cast("SectionEvidence | None", options.get("evidence")),
    )


@dataclass(slots=True)
class SkillContext:
    gra_eff: Row
    infobox: dict[str, object]
    parsed_args: BuilderOptions | None
    options: SkillOptions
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
class SectionOptions:
    meta_tooltip: bool = False
    commands: Mapping[Row, Row] | None = None
    gem_title: str = ""
    translation_path: str | None = None
    evidence: SectionEvidence | None = None


class SectionOptionKeys(TypedDict, total=False):
    meta_tooltip: bool
    commands: Mapping[Row, Row] | None
    gem_title: str
    translation_path: str | None
    evidence: SectionEvidence | None


def section_options(options: Mapping[str, object]) -> SectionOptions:
    validate_options("stat_sections", options, SectionOptionKeys)
    return SectionOptions(
        meta_tooltip=bool(options.get("meta_tooltip", False)),
        commands=cast("Mapping[Row, Row] | None", options.get("commands")),
        gem_title=cast("str", options.get("gem_title", "")),
        translation_path=cast("str | None", options.get("translation_path")),
        evidence=cast("SectionEvidence | None", options.get("evidence")),
    )


@dataclass(slots=True)
class SectionContext:
    effect: Row
    gem_effect: Row | None
    translation: TranslationFile
    levels: Sequence[Row]
    primary_text: str
    options: SectionOptions
    additional_effects: list[Row | None] = dataclass_field(default_factory=list)
    additional_stat_sets: list[Row | None] = dataclass_field(default_factory=list)
    cleric_skill: bool = False
    gem_levels: list[int] = dataclass_field(default_factory=list)
    index: IndexMap = dataclass_field(init=False)
    source_text: dict[str, str] | None = None
    duration_sections: set[str] = dataclass_field(default_factory=set)
    seen: set[str] = dataclass_field(default_factory=set)


@dataclass(slots=True)
class StatSectionRequest:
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
class GrantedRule:
    parent: Row
    active: Row | None
    tf: TranslationFile
    is_support: bool
    default_label: str


@dataclass(frozen=True, slots=True)
class ActionIndexes:
    strings: IndexMap
    timing: IndexMap


@dataclass(slots=True)
class ActionSkill:
    action: Row
    active: Row
    parent: Row
    parent_axis: dict[int, Row]
    tf: TranslationFile
    path: str
    indexes: ActionIndexes
    standalone: bool


def row_id(row: Row) -> int:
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
PROJECTILE_IDS = {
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
