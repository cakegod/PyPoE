"""Render PoE 2 skills from the client effect and stat-set tables."""

import os
import posixpath
import re
from dataclasses import dataclass, field
from functools import cached_property

from PyPoE.game.formats.translations import (
    MissingIdentifierWarning,
)
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.gems.infobox import gem_name
from PyPoE.wiki.poe2.minion_commands import command_target, is_command
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.poe2.skill_properties import (
    effect_properties,
    section_attack_damage,
    section_critical_chance,
)
from PyPoE.wiki.poe2.skill_stats import (
    hidden_stat_set,
    legacy_level_keys,
    level_axis,
    quality_fallback,
    quality_lines,
    section_values,
    single_gem_level,
    stat_values,
)
from PyPoE.wiki.selection import SkillSelection
from PyPoE.wiki.skill_effects import load_skill_filters, unique_effects
from PyPoE.wiki.skill_fields import POE2_FIELDS
from PyPoE.wiki.skill_progression import SkillLevel, skill_progression

_CONTEXT_SUFFIX = re.compile(r"\((?:<<support_context_(?:attack|spell)>>|\[Matching\|[AS]\])\)$")


def _display_sections(groups, order):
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
    for name in (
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
        "Twister",
        "WhirlingBlades",
    )
} | {
    "AcidicConcoctionPlayer": "Metadata/Projectiles/PoisonousConcoction",
    "AncestralCryPlayer": "Metadata/Projectiles/VolcanicEruptionProjectile",
    "AncestralCryProjectilePlayer": "Metadata/Projectiles/VolcanicEruptionProjectile",
    "AncestralCryShockwavePlayer": "Metadata/Projectiles/VolcanicEruptionProjectile",
    "ArcPlayer": "Metadata/Projectiles/ProjectileArcProjectile",
    "ArmourPiercingBoltsPlayer": "Metadata/Projectiles/ArmourPiercingBoltRapidShot",
    "ArohonguiBloodMoonFragmentsPlayer": "Metadata/Projectiles/BallisticIceChunkBloodMoon",
    "BallLightningPlayer": "Metadata/Projectiles/BallLightningPlayer",
    "BlazingVortexPlayer": "Metadata/Projectiles/FireTornadoShotArrow",
    "BleedingConcoctionPlayer": "Metadata/Projectiles/PoisonousConcoction",
    "BloodstalkerProjectilePlayer": "Metadata/Projectiles/Bloodstalker",
    "BonestormPlayer": "Metadata/Projectiles/BoneSpikePlayer",
    "BrinerotArcingLightningPlayer": "Metadata/Projectiles/ProjectileArcProjectile",
    "ChargedArcBoltsPlayer": "Metadata/Projectiles/ChargedBladeBoltArcProjectile",
    "ChargedSlashPlayer": "Metadata/Projectiles/ChargedBladeBoltArcProjectile",
    "ClusterTrapPlayer": "Metadata/Projectiles/ClusterTrapBomblets",
    "CrossbowRequiemPlayer": "Metadata/Projectiles/RapidShotRequiem",
    "DarkEffigyProjectilePlayer": "Metadata/Projectiles/DarkEffigy",
    "EscapeShotIceFragmentPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "EssenceDrainPlayer": "Metadata/Projectiles/Siphon",
    "ExplosiveConcoctionPlayer": "Metadata/Projectiles/PoisonousConcoction",
    "ExplosiveShotPlayer": "Metadata/Projectiles/IncendiaryBoltPowerShot",
    "ExplosiveSpearPlayer": "Metadata/Projectiles/RemoteSpear",
    "EyeOfWinterPlayer": "Metadata/Projectiles/FrozenSphere",
    "FireRuneFireDjinn": "Metadata/Projectiles/FireDjinnFireRune",
    "FireboltPlayer": "Metadata/Projectiles/Fireball",
    "FlameEffigyProjectilePlayer": "Metadata/Projectiles/FlameEffigy",
    "FragmentationRoundsPlayer": "Metadata/Projectiles/ArmourPiercingBoltBurstShot",
    "FrostboltPlayer": "Metadata/Projectiles/GreaterFrostbolt",
    "FulminatingConcoctionPlayer": "Metadata/Projectiles/PoisonousConcoction",
    "GalvanicRoundsPlayer": "Metadata/Projectiles/StormblastBoltRapidShot",
    "GasArrowPlayer": "Metadata/Projectiles/GasCloudArrow",
    "GlacialBoltPlayer": "Metadata/Projectiles/FreezingBoltPowerShot",
    "GlacialLancePlayer": "Metadata/Projectiles/glacial_lance",
    "GravenStakesPlayer": "Metadata/Projectiles/GravenStakeProjectile",
    "HailstormRoundsPlayer": "Metadata/Projectiles/FreezingBoltSiegeCascade",
    "HighVelocityRoundsPlayer": "Metadata/Projectiles/ArmourPiercingBoltPowerShot",
    "IceFragmentsFreezingTrapPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "IceFragmentsPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "IceShardsPlayer": "Metadata/Projectiles/FreezingBoltRapidShot",
    "IceTippedArrowsIceFragmentPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "IncendiaryShotPlayer": "Metadata/Projectiles/IncendiaryBoltBurstShot",
    "LightningRodPlayer": "Metadata/Projectiles/LightningRodRainArrow",
    "LightningSpearPlayer": "Metadata/Projectiles/LightningBurstSpear",
    "MeleeBowPlayer": "Metadata/Projectiles/DefaultArrow",
    "MeleeCrossbowPlayer": "Metadata/Projectiles/PowerShotDefaultBolt",
    "NightfallSoaringMidnightPlayer": "Metadata/Projectiles/NightfallShieldProjectile",
    "PermafrostBoltsPlayer": "Metadata/Projectiles/FreezingBoltBurstShot",
    "PlasmaBlastPlayer": "Metadata/Projectiles/StormblastBoltPowerShot",
    "RapidShotPlayer": "Metadata/Projectiles/RapidShotDefaultBolt",
    "SeethingMetalProjectilePlayer": "Metadata/Projectiles/SwordAssaultOne",
    "SeethingMetalReservationPlayer": "Metadata/Projectiles/SwordAssaultOne",
    "ShardOfWinterFragmentsPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "ShatteringConcoctionPlayer": "Metadata/Projectiles/PoisonousConcoction",
    "ShieldThrowPlayer": "Metadata/Projectiles/ShieldThrowShieldRig",
    "ShockburstShardsPlayer": "Metadata/Projectiles/StormblastBoltBurstShot",
    "SiegeBallistaProjectilePlayer": "Metadata/Projectiles/ArtilleryBallistaBolt",
    "SiegeCascadePlayer": "Metadata/Projectiles/IncendiaryBoltSiegeCascade",
    "SnipePlayer": "Metadata/Projectiles/ChannelledSnipeDefaultProjectile",
    "StaggeringPalmProjectilePlayer": "Metadata/Projectiles/WindPalmProjectile",
    "StormLancePlayer": "Metadata/Projectiles/OverchargedSpear",
    "StormblastBoltsPlayer": "Metadata/Projectiles/StormblastBoltSiegeCascade",
    "StormcallerArrowPlayer": "Metadata/Projectiles/ShockingArrow",
    "SulphiteGrenadePlayer": "Metadata/Projectiles/ShockGrenadeSulphite",
    "TornadoShotPlayer": "Metadata/Projectiles/TornadoShotArrow",
    "TriggeredBloodMoonCrystalPlayer": "Metadata/Projectiles/BallisticIceChunkBloodMoon",
    "TriggeredCaltropsPlayer": "Metadata/Projectiles/Caltrop",
    "TriggeredDeadlyCurrentAttackPlayer": "Metadata/Projectiles/TriggeredDeadlyCurrent",
    "TriggeredDeadlyCurrentPlayer": "Metadata/Projectiles/TriggeredDeadlyCurrent",
    "TriggeredEmpoweredSparkPlayer": "Metadata/Projectiles/Spark",
    "TriggeredEmpoweredSparkPlayerTwo": "Metadata/Projectiles/Spark",
    "TriggeredFleshChunksOnKillPlayer": "Metadata/Projectiles/BallisticFleshChunk",
    "TriggeredHaemocrystalsPlayer": "Metadata/Projectiles/HaemocrystalFragment",
    "TriggeredRuneforgedBladesPlayer": "Metadata/Projectiles/RuneForgedBlade",
    "TriggeredSupportDismemberPlayer": "Metadata/Projectiles/BallisticFleshChunk",
    "TriggeredSupportFrozenSpiteIceFragmentPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "TriggeredSupportGougePlayer": "Metadata/Projectiles/BallisticFleshChunk",
    "TriggeredSupportSplinteringIceIceFragmentAttackPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "TriggeredSupportSplinteringIceIceFragmentSpellPlayer": "Metadata/Projectiles/BallisticIceChunk",
    "TriggeredTrailOfCaltropsPlayer": "Metadata/Projectiles/Caltrop",
    "TriggeredVolcanicEruptionPlayer": "Metadata/Projectiles/VolcanicEruptionProjectile",
    "VineArrowPlayer": "Metadata/Projectiles/PoisonVineArrow",
    "VolcanicFissurePlayer": "Metadata/Projectiles/VolcanicSlamMortar",
    "VolcanoPlayer": "Metadata/Projectiles/VolcanoProjectile",
    "WeaponGrantedChaosboltPlayer": "Metadata/Projectiles/WandProjectileChaosbolt",
    "WhirlwindLancePlayer": "Metadata/Projectiles/WindstormLance",
}


class UntranslatedSkillStatWarning(MissingIdentifierWarning):
    """The stat has no display string; the wiki output retains its ID and value."""


class WikiCondition(parser.WikiCondition):
    NAME = "Skill"
    INDENT = 0


@dataclass(slots=True)
class SectionEvidence:
    """Keep translated text and source gaps separate from the draft."""

    text: dict[str, str] = field(default_factory=dict)
    missing: dict[str, set[int]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    untranslated: set[str] = field(default_factory=set)
    partial_inputs: set[str] = field(default_factory=set)

    def check_progression(self, stats, timing):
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

    def check(self, owner, rows, expected):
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


class SkillParserShared(parser.BaseParser):
    _GEPL_COPY = POE2_FIELDS.effect_fields
    _GESSPL_COPY = POE2_FIELDS.stat_fields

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
        infobox: dict,
        parsed_args,
        max_level=None,
        msg_name=None,
        skill_gem=None,
        gem_effect=None,
        evidence=None,
    ):
        def warn(message: str) -> None:
            if evidence is not None:
                evidence.warnings.append(message)
                if not gem_item:
                    return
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
        gem_item = gem_effect is not None
        req_levels = {}
        if skill_gem and not gra_eff["IsSupport"]:
            req_levels = level_axis(
                self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType").get(
                    skill_gem["ItemExperienceType"], ()
                ),
                "ItemCurrentLevel",
            )
        fixed = (
            single_gem_level(skill_gem["ItemExperienceType"], req_levels, effect_levels, set_levels)
            if gem_item and skill_gem and not gra_eff["IsSupport"]
            else None
        )
        levels = (
            [fixed]
            if fixed
            else [
                SkillLevel(number, effect_levels.get(number), set_levels[number])
                for number in legacy_level_keys(set_levels)
            ]
        )
        if not levels and not gem_item:
            raise ValueError(f"{msg_name}: no primary stat-set level 1 for the legacy projection")
        if evidence is not None and not gem_item:
            evidence.check_progression(set_levels, effect_levels)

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

        commands = {}
        if gem_item:
            for granted in (gra_eff, *gem_effect["AdditionalGrantedEffects"]):
                if granted and is_command(granted) and (action := command_target(self.rr, granted)):
                    commands[granted] = action

        # The command is the player skill. Only its text comes from the minion.
        display = commands[gra_eff]["ActiveSkill"] if gra_eff in commands else act_skill
        if display:
            if display["Description"]:
                infobox["gem_description"] = parser.process_keywords(
                    "<br>".join(display["Description"].splitlines())
                )
            if display["DisplayedName"]:
                infobox["active_skill_name"] = (
                    gem_name(display["DisplayedName"]) if gem_item else display["DisplayedName"]
                )
        if act_skill and (requirements := act_skill["WeaponRequirements"]):
            classes = requirements["WieldableClasses"]
            infobox["item_class_id_restriction"] = ", ".join(
                game_id(wc["ItemClass"]) for wc in classes
            )
            if requirements["String"]:
                equipment = requirements["String"]["Text"]
            else:
                categories = []
                for item_class in sorted(
                    (wc["ItemClass"] for wc in classes), key=lambda row: row.rowid
                ):
                    category = item_class["ItemClassCategory"]
                    name = item_class["Name"]
                    if name:
                        # Keep the category link target, but use the localized
                        # class name for the tooltip, including irregular plurals.
                        if category and re.fullmatch(r"\[[^|\]]+\]", category["Text"]):
                            name = category["Text"][:-1] + "|" + name + "]"
                        categories.append(name)
                    elif category and category["Text"]:
                        categories.append(category["Text"])
                    elif self.lang == "English":
                        categories.append(game_id(item_class))
                equipment = ", ".join(categories)
            infobox["equipment_requirement"] = parser.process_keywords(equipment)

        # From GrantedEffects.dat64
        infobox["skill_id"] = game_id(gra_eff)

        if gem_item and (speed := self._projectile_speed(gra_eff)):
            infobox["projectile_speed"] = speed

        if gra_eff["IsSupport"]:
            infobox["is_support"] = True
            # Only recent schemas expose this support-only property.
            if (
                gem_item
                and (level := effect_levels.get(1))
                and "ReservationMultiplier" in level.keys()  # noqa: SIM118 - DatRecord iterates values
            ):
                multiplier = level["ReservationMultiplier"]
                if multiplier and multiplier != 100:
                    infobox["reservation_multiplier"] = multiplier
        else:
            infobox["cast_time"] = gra_eff["CastTime"] / 1000

        if len(gra_eff["CostTypes"]) > 0:
            infobox["static_cost_types"] = ",".join(game_id(ct) for ct in gra_eff["CostTypes"])
            # cost_types are static so no need for 'static_'?
            # infobox["cost_types"] = ",".join(ct["Id"] for ct in gra_eff["CostTypes"])

        # Module:Skill derives max_level from the emitted progression. An explicit
        # wikitext value is a string and cannot index its numeric level rows.

        # Supports with a full progression scale with the socketed gem.
        # Short legacy support progressions retain the single-level summary.
        scaled_support = gem_item and gra_eff["IsSupport"] and len(levels) >= 20
        if scaled_support:
            max_level = 20
        max_level = min(20, len(levels), max_level if max_level is not None else 20)
        first = 0
        if not fixed and gem_item and skill_gem is not None and not gra_eff["IsSupport"]:
            tier = skill_gem["CraftingLevel"]
            if 1 < tier <= max_level:
                infobox["gem_min_level"] = tier
                first = tier - 1

        self._write_quality(
            infobox, gra_eff, tf, act_skill, visible=[row.stats for row in levels[first:max_level]]
        )
        if gem_item:
            # Keep numeric quality slots owned by the primary effect. The
            # displayed bonuses can also come from a separately granted skill.
            key = "quality_type1_stat_text"
            bonuses = infobox.get(key, "").split("<br>") if infobox.get(key) else []
            for extra in (*gem_effect["AdditionalGrantedEffects"], *commands.values()):
                if not extra:
                    continue
                owner = extra["ActiveSkill"]
                path = owner["StatDescription"] if owner else "meta_gem_stat_descriptions.csd"
                secondary = {}
                self._write_quality(secondary, extra, self.tc[path], owner)
                if secondary.get(key):
                    bonuses.extend(secondary[key].split("<br>"))
            if bonuses:
                infobox[key] = "<br>".join(dict.fromkeys(bonuses))

        if not levels:
            warn(f"{msg_name}: no primary stat-set level 1; exporting without progression.")
            return
        if fixed and fixed.number != 1:
            infobox["gem_fixed_level"] = fixed.number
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
            untranslated=evidence.untranslated if evidence is not None else None,
            warn_missing_range=lambda key: warn(
                f'{msg_name}: no minimum or maximum level value for "{key}".'
            ),
        )
        summary = progression.summary
        POE2_FIELDS.write(infobox, summary.fields, support=gra_eff["IsSupport"])
        self._write_stats(infobox, summary.values, "static_")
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
                body = "<br>".join(filter(None, (hint.only()["Text"], body)))
        primary_text = parser.process_keywords(body)
        meta_tooltip = gem_item and skill_gem is not None and skill_gem["GemType"] == 2
        sections = self._stat_sections(
            gra_eff,
            gem_effect,
            tf,
            [row.stats for row in levels[first:max_level]],
            primary_text,
            meta_tooltip=meta_tooltip,
            commands=commands,
            gem_title=(gem_effect["Name"] or msg_name) if gem_item else "",
            translation_path=act_skill["StatDescription"] if act_skill else None,
            evidence=evidence,
        )
        if gem_item:
            for i, (label, text, is_support) in enumerate(sections, 1):
                if label and not parser.visible_name(label):
                    warn(f"Client marks section {i} label as internal: {label}")
                    label = ""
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

        for source, block in progression.levels[:20]:
            level = source.number
            prefix = f"level{level}"
            infobox[prefix] = True  # Legacy presence flag; the suffix is the level.
            prefix += "_"

            if skill_gem is not None and (requirement := req_levels.get(level)) is not None:
                infobox[prefix + "level_requirement"] = requirement["Level"]

                for attr, requirement_field in (
                    ("Str", "strength_requirement"),
                    ("Dex", "dexterity_requirement"),
                    ("Int", "intelligence_requirement"),
                ):
                    if skill_gem[attr]:
                        infobox[prefix + requirement_field] = gem_stat_requirement(
                            requirement["Level"], skill_gem[attr]
                        )

            POE2_FIELDS.write(infobox, block.fields, prefix)
            if block.lines:
                infobox[prefix + "stat_text"] = parser.strip_keywords(
                    self._format_lines(block.lines)
                )
            self._write_stats(infobox, block.values, prefix)

    def _projectile_speed(self, effect):
        projectile = _PROJECTILE_IDS.get(game_id(effect))
        if projectile:
            try:
                match = self._index_for("Projectiles.dat64", "Id").get(projectile)
            except FileNotFoundError:
                return None
            if match and (speed := match.only()["ProjectileSpeed"]):
                return f"{speed / 100:g}"
        return None

    def _additional_properties(self, granted, rows, copied, parent_skill=None):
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
            timing.get(granted, ()),
            visible,
            strings,
            copied=copied,
            parent_skill=parent_skill,
        )
        if self.lang == "English" and (speed := self._projectile_speed(granted)):
            lead.append(f"Projectile Speed: {speed} metres per second")
        return lead

    def _write_quality(self, infobox, gra_eff, tf, act_skill, *, visible=()):
        qual_stats = self._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey").get(
            gra_eff, ()
        )

        if qual_stats:
            prefix = "quality_type1_"
            quality_values: dict[str, int] = {}
            # Some bonuses modify one operand of a multi-stat description.
            # Keep the owning duration/cap in the lookup but never project it
            # as a numeric quality stat or scale it with quality.
            companions = {}
            if visible and game_id(gra_eff) in {
                "ArcticArmourPlayer",
                "PlagueBearerPlayer",
                "StoneWardPlayer",
                "SelfSacrificePlayer",
            }:
                _, companions = section_values(gra_eff["StatSet"], visible, [{} for _ in visible])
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
                    text = quality_lines(tf, bonus, self.lang, companions=companions)
                    if bonus and act_skill:
                        for number, extra in enumerate(gra_eff["AdditionalStatSets"], 1):
                            if extra is None or hidden_stat_set(extra):
                                continue
                            local_tf = self._section_translation(
                                act_skill["StatDescription"], number, tf
                            )
                            if local_tf is not tf:
                                # One stat can describe distinct effects in each tab
                                # (e.g. impact radius vs. cloud radius).
                                text.extend(
                                    quality_lines(local_tf, bonus, self.lang, companions=companions)
                                )
                    if not text and bonus and act_skill:
                        # Shield Wall and Trinity define quality only in the
                        # common gem dictionary, not the skill's stat sets.
                        text = quality_lines(
                            self.tc["gem_stat_descriptions.csd"],
                            bonus,
                            self.lang,
                            companions=companions,
                        )
                    if not text and bonus and stats_key == "Stats":
                        text = quality_fallback(game_id(gra_eff), bonus, self.lang)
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

        for key, kind in (("S", "spell"), ("A", "attack")):
            label = label.replace(f"[Matching|{key}]", f"<<support_context_{kind}>>")
        label = re.sub(r"(?<=\S)\((?=<<support_context_)", " (", label)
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
        commands=None,
        gem_title="",
        translation_path=None,
        evidence=None,
    ):
        additional_effects = gem_effect["AdditionalGrantedEffects"] if gem_effect else ()
        cleric_skill = gem_title and game_id(effect) == "SummonSkeletalClericsPlayer"
        if (
            not effect["AdditionalStatSets"]
            and not additional_effects
            and not commands
            and not cleric_skill
        ):
            return [("", primary_text, False)] if primary_text else []

        def label_for(stat_set, default):
            label = stat_set["Label"]
            if not label or not label["Text"]:
                return default
            text = label["Text"]
            # A local label such as "Pulse" can belong to both the attack and
            # spell. Keep the client's context token for _section_label to localize.
            if (
                gem_title
                and not _CONTEXT_SUFFIX.search(text)
                and (context := _CONTEXT_SUFFIX.search(default))
            ):
                return f"{text} {context[0]}"
            return text

        index = self._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet")
        source_text = evidence.text if evidence is not None else None
        gem_levels = [row["GemLevel"] for row in levels]
        if not gem_levels:
            return [("", primary_text, False)] if primary_text else []

        def local_rows(stat_set, axis=gem_levels):
            rows = level_axis(index.get(stat_set, ()), "GemLevel")
            if evidence is not None:
                evidence.check(stat_set, rows, axis)
            return [rows.get(level) for level in axis]

        def inherited_rows(stat_set, rows):
            return [stat_values(stat_set, row) for row in rows]

        def section(stat_set, rows, inherited, tf, default_label, lead=(), parent_rows=()):
            tags, values = section_values(stat_set, rows, inherited)
            try:
                attack = stat_set["UseSetAttackMulti"]
            except KeyError:  # Older schemas do not have this flag.
                attack = False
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
            translated = tf.get_translation(tags, values, full_result=True, lang=self.lang)
            lines = [
                line
                for _, line in sorted(
                    zip(translated.tf_indices, translated.found_lines, strict=True)
                )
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
                    if attack or any(
                        "BaseMultiplier" in row.keys() and row["BaseMultiplier"]  # noqa: SIM118
                        for row in (rows[0], rows[-1])
                    ):
                        if damage := section_attack_damage(rows[0], rows[-1], strings):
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
            return label_for(stat_set, default_label), text

        primary_set = effect["StatSet"]
        active = effect["ActiveSkill"] if meta_tooltip else None
        default = active["DisplayedName"] if active else gem_title
        if gem_title and effect["IsSupport"] and self.lang == "English":
            default = "Support"
        primary_label = label_for(primary_set, default)
        if source_text is not None:
            source_text[game_id(primary_set)] = primary_text
        sections = [(primary_label, primary_text, False)] if primary_text else []
        inherited = inherited_rows(primary_set, levels)
        seen = {game_id(primary_set)}
        for index_number, extra in enumerate(effect["AdditionalStatSets"], 1):
            if extra is None or hidden_stat_set(extra) or game_id(extra) in seen:
                continue
            seen.add(game_id(extra))
            local_tf = self._section_translation(translation_path, index_number, translation)
            if result := section(
                extra, local_rows(extra), inherited, local_tf, "", parent_rows=levels
            ):
                # An unnamed child can repeat a shared property verbatim
                # (Forge of the Molten One). Keep every named or distinct hit.
                if gem_title and not result[0] and result[1] in primary_text.split("<br>"):
                    continue
                sections.append((*result, False))

        # GemEffects indexes whole granted effects (primary = 0), not individual
        # stat sets. Keep empty slots so a hidden effect never shifts later IDs.
        groups = [sections]
        for granted in additional_effects:
            sections = []
            groups.append(sections)
            if not granted or not granted["StatSet"]:
                continue
            active = granted["ActiveSkill"]
            tf = self.tc[active["StatDescription"]] if active else translation
            is_support = meta_tooltip and granted["IsSupport"]
            if is_support:
                tf = self.tc["meta_gem_stat_descriptions.csd"]
            default_label = "Support" if is_support else active["DisplayedName"] if active else ""
            # Frozen Vortex's secondary skill still carries an internal prefix.
            # Only reuse a name corroborated by the public gem variant itself.
            if gem_title and default_label == f"[DNT-UNUSED] {gem_title}":
                default_label = gem_title
            parent = granted["StatSet"]
            axis = gem_levels
            # A support itself has one level, but its triggered active skill
            # may scale with the supported gem. Never extend fixed skills.
            if active and not granted["IsSupport"] and effect["IsSupport"]:
                available = level_axis(index.get(parent, ()), "GemLevel")
                own = legacy_level_keys(available)
                if evidence is not None and own:
                    # Check before a missing key truncates the copied progression.
                    last = max(key for key in available if 1 <= key <= 20)
                    evidence.check(parent, available, range(1, last + 1))
                if len(own) > 1:
                    axis = own[:20]
            parent_rows = local_rows(parent, axis)
            lead = []
            if is_support:
                lead = self._additional_properties(granted, parent_rows, False)
            elif active and not granted["IsSupport"] and granted not in (commands or {}):
                main = effect["ActiveSkill"]
                lead = self._additional_properties(granted, parent_rows, axis != gem_levels, main)
                description = active["Description"]
                if (
                    description
                    and (not main or description != main["Description"])
                    and not description.startswith("[DNT")
                ):
                    lead.append(description)
            for index_number, stat_set in enumerate((parent, *granted["AdditionalStatSets"])):
                if stat_set is None or hidden_stat_set(stat_set) or game_id(stat_set) in seen:
                    continue
                seen.add(game_id(stat_set))
                base = (
                    [{} for _ in axis]
                    if stat_set == parent
                    else inherited_rows(parent, parent_rows)
                )
                path = active["StatDescription"] if active and not is_support else None
                local_tf = self._section_translation(path, index_number, tf)
                if result := section(
                    stat_set,
                    parent_rows if stat_set == parent else local_rows(stat_set, axis),
                    base,
                    local_tf,
                    default_label,
                    lead if stat_set == parent else (),
                    parent_rows if stat_set != parent else (),
                ):
                    sections.append((*result, is_support))

        try:
            order = gem_effect["GrantedEffectDisplayOrder"] if gem_title and gem_effect else ()
        except KeyError:  # Older schemas have no display order.
            order = ()
        sections = _display_sections(groups, order)

        # Skeletal Cleric acts autonomously. Its two skills belong to the
        # summoned monster, not to the player's command list.
        actions = list((commands or {}).items())
        if cleric_skill:
            monsters = self._index_for("MonsterVarieties.dat64", "Id")
            cleric = monsters.get(
                "Metadata/Monsters/Skeletons/PlayerSummoned/SkeletonClericPlayerSummoned_"
            )
            if cleric:
                abilities = {str(game_id(e)): e for e in cleric.only()["GrantedEffects"] if e}
                for name in ("ResurrectSkeletonClericMinion", "HealSkeletonClericMinion"):
                    if name in abilities:
                        actions.append((None, abilities[name]))
        if actions:
            strings = self._index_for("ClientStrings.dat64", "Id")
            timing = self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
            for command, action in actions:
                standalone = command == effect
                if command and not standalone:
                    owner = command["StatSet"]
                    command_rows = [row for row in local_rows(owner) if row is not None]
                    cost = effect_properties(
                        command, timing.get(command, ()), command_rows, strings, command=True
                    )
                    if cost:
                        label = label_for(owner, "")
                        text = parser.process_keywords(self._format_lines(cost))
                        if sections and label and sections[-1][0] == label:
                            sections[-1] = (label, text + "<br>" + sections[-1][1], False)
                        else:
                            sections.append((label, text, False))

                active = action["ActiveSkill"]
                path = active["StatDescription"]
                tf = self.tc[path]
                parent = action["StatSet"]
                parent_axis = level_axis(index.get(parent, ()), "GemLevel")
                for number, owner in enumerate((parent, *action["AdditionalStatSets"])):
                    if owner is None or hidden_stat_set(owner):
                        continue
                    axis = level_axis(index.get(owner, ()), "GemLevel")
                    keys = sorted(key for key in axis if 1 <= key <= 20)
                    if not keys:
                        continue
                    if gem_levels[0] in keys:
                        keys = [key for key in keys if key >= gem_levels[0]]
                    if evidence is not None:
                        # A minion action can have its own fixed level. Only
                        # infer missing keys between its visible endpoints.
                        evidence.check(owner, axis, range(keys[0], keys[-1] + 1))
                    rows = [axis[key] for key in keys]
                    lead = []
                    if not number:
                        if not standalone and active["Description"]:
                            lead.append(active["Description"])
                        lead.extend(
                            effect_properties(action, timing.get(action, ()), rows, strings)
                        )
                        if self.lang == "English" and (speed := self._projectile_speed(action)):
                            lead.append(f"Projectile Speed: {speed} metres per second")
                    base = (
                        [stat_values(parent, parent_axis.get(key)) for key in keys]
                        if number
                        else [{} for _ in keys]
                    )
                    local_tf = self._section_translation(path, number, tf)
                    if result := section(
                        owner, rows, base, local_tf, active["DisplayedName"], lead
                    ):
                        sections.append((*result, False))

        if gem_title and len(sections) > 1 and not any(label for label, _, _ in sections):
            # Some effects (e.g. Void Illusion) are unnamed pieces of one skill.
            return [(gem_title, "<br>".join(text for _, text, _ in sections), False)]
        if len(sections) == 1 and sections[0][1] == primary_text:
            return [("", primary_text, False)]
        return sections


class SkillParser(SkillSelection[ExporterResult], SkillParserShared):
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

    def _effects_from_named_skills(self, active_skills):
        table = self.rr["GrantedEffects.dat64"]
        table.ensure_index("ActiveSkill")
        index = table.index["ActiveSkill"]
        return unique_effects(
            effect
            for skill in active_skills
            if skill["DisplayedName"]
            for effect in index.get(skill, ())
        )

    def export(self, parsed_args, skills):
        self._image_init(parsed_args=parsed_args)
        console("Found %s skills, parsing..." % len(skills))
        pages = ExporterResult()
        names = set(getattr(parsed_args, "name", None) or ())
        ids = set(getattr(parsed_args, "id", None) or ())
        exact = bool(names or ids)
        gem_effects = self._index_for("GemEffects.dat64", "GrantedEffect") if skills else {}
        for skill in skills:
            key = "GrantedEffects"
            try:
                skill_id = game_id(skill)
                if not skill_id.strip():
                    raise ValueError(f"Missing skill ID at row {skill.rowid}")
                key = skill_id
                if skill in gem_effects:
                    pages.skipped.append((key, "Gem effect; use pypoe gem export NAME"))
                    continue
                data = {}
                evidence = SectionEvidence()
                self._skill(skill, data, parsed_args, evidence=evidence)
                if data.get("skill_id") != key:
                    raise ValueError("Missing or incorrect skill_id")
                pages.add_template(
                    WikiCondition(data, parsed_args),
                    title="Skill:" + self._format_wiki_title(key),
                    out_file=f"skill_{key}.txt",
                    hold=evidence.standalone_hold(),
                )
                names.discard(data.get("active_skill_name"))
                ids.discard(key)
            except Exception as exc:
                if exact:
                    raise ValueError(
                        f"Cannot export {key}: {exc}. Refusing a partial export."
                    ) from exc
                pages.failures.append((key, f"{type(exc).__name__}: {exc}"))
        # One name can resolve to both a standalone effect and a gem. Only
        # reject a name if no standalone draft satisfied that request.
        if missing := names | ids:
            hint = " For gem effects, use pypoe gem export NAME." if pages.skipped else ""
            raise ValueError(f"No standalone skill for {', '.join(sorted(missing))}.{hint}")
        return pages
