"""Check rendered fields against the original client rows, not display names."""

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence

from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.gems.comparison import normalize_stat_text
from PyPoE.wiki.poe2.gems.infobox import GEM_TABLES, gem_table_rows
from PyPoE.wiki.poe2.minion_commands import command_target, is_command
from PyPoE.wiki.poe2.parser import process_keywords, use_data_context
from PyPoE.wiki.poe2.skill_stats import hidden_stat_set, level_axis, single_gem_level, stat_values

_SECTIONS = re.compile(r"skill_section[1-9]\d*_text\Z")


def _canonical(value: str, key: str) -> object:
    # MediaWiki expands this escape back to a literal pipe after separating arguments.
    value = value.replace("{{!}}", "|")
    if key in GEM_TABLES:
        rows = gem_table_rows(key, value)
        return sorted(rows) if key == "gem_stats" else rows
    if _SECTIONS.fullmatch(key):
        return [line.strip() for line in value.strip().splitlines()]
    return normalize_stat_text(key, value.strip())


def missing_fields(data: Mapping[str, object], arguments: Mapping[str, str]) -> list[str]:
    """Check the actual wikitext survived formatting, including delimiters and wiki links."""
    expected = {
        key: _canonical(str(value), key) for key, value in data.items() if value is not None
    }
    found = {key: _canonical(value, key) for key, value in arguments.items()}
    return sorted(
        key for key in expected.keys() | found.keys() if expected.get(key) != found.get(key)
    )


def _numeric(value: str | None, expected: object) -> bool:
    if value is None or expected is None:
        return value is expected
    try:
        number = float(value)
        if isinstance(expected, int):
            return number == expected
        return math.isclose(number, float(str(expected)), abs_tol=1e-8, rel_tol=1e-6)
    except ValueError:
        return False


def check_progression(
    args: Mapping[str, str],
    *,
    primary: Mapping[int, DatRecord],
    timing: Mapping[int, DatRecord],
    experience: Mapping[int, DatRecord],
    cost_types: Sequence[str],
    attributes: Mapping[str, int],
    tier: int,
    support: bool,
    fixed_level: int | None = None,
) -> list[dict[str, object]]:
    """Check the compact projection against the keyed DAT axes, not another export."""
    findings: list[dict[str, object]] = []

    def flag(severity: str, check: str, **detail: object) -> None:
        findings.append({"severity": severity, "check": check, **detail})

    table = gem_table_rows("gem_levels", args.get("gem_levels", ""))
    static = dict(gem_table_rows("gem_static", args.get("gem_static", ""))[1:])

    def static_value(field: str) -> str | None:
        return static.get(field, args.get("static_" + field))

    levels = {int(row[0]): dict(zip(table[0], row, strict=True)) for row in table[1:]}
    first_gap = next((level for level in range(1, 21) if level not in primary), 21)
    expected = {fixed_level} if fixed_level is not None else set(range(1, first_gap))
    marker = fixed_level if fixed_level and fixed_level > 1 else None
    if not _numeric(args.get("gem_fixed_level"), marker):
        flag("error", "wrong_fixed_level", expected=marker, actual=args.get("gem_fixed_level"))
    if [row[0] for row in table[1:]] != list(map(str, sorted(expected))):
        flag("error", "wrong_level_keys", expected=sorted(expected), actual=sorted(levels))
    if gaps := sorted(level for level in primary.keys() - expected if level <= 20):
        flag("review", "unprojected_primary_levels", levels=gaps)
    if not expected and not gaps:
        flag("review", "no_primary_progression")

    playable = expected if support or tier <= 1 else {level for level in expected if level >= tier}
    floor = tier if not support and tier > 1 and playable else None
    if not _numeric(args.get("gem_min_level"), floor):
        flag("error", "wrong_display_start", expected=floor, actual=args.get("gem_min_level"))
    if not support and tier > 1 and not playable:
        flag("review", "engraving_tier_outside_projection", tier=tier)
    if not support and (missing := sorted(playable - experience.keys())):
        flag("review", "missing_playable_requirements", levels=missing)
    if missing := sorted(playable - timing.keys()):
        flag("review", "missing_playable_effect_rows", levels=missing)
    if extra := sorted(
        level
        for level in timing.keys() - primary.keys()
        if fixed_level is None and not support and max(1, tier) <= level <= 20
    ):
        flag("review", "effect_only_playable_rows", levels=extra)

    mismatches: dict[str, list[dict[str, object]]] = {}

    def check(field: str, level: int, want: object, *, default: str | None = None) -> None:
        actual = levels[level].get(field) or static_value(field) or default
        if not _numeric(actual, want):
            mismatches.setdefault(field, []).append(
                {"level": level, "expected": want, "actual": actual}
            )

    mismatched_cost_shape = []
    cost_types_text = [
        part.strip() for part in (static_value("cost_types") or "").split(",") if part.strip()
    ]
    if cost_types_text != list(cost_types):
        flag("error", "wrong_cost_types", expected=list(cost_types), actual=cost_types_text)
    for level in sorted(expected & levels.keys()):
        if xp := experience.get(level):
            if not support:
                check("level_requirement", level, xp["Level"])
                for attribute, coefficient in attributes.items():
                    check(
                        attribute + "_requirement",
                        level,
                        gem_stat_requirement(xp["Level"], coefficient) if coefficient else None,
                    )
        check(
            "damage_multiplier", level, 100 + primary[level]["BaseMultiplier"] / 100, default="100"
        )
        row = primary[level]
        columns = row.keys()
        if "SpellCritChance" in columns:
            spell, attack = row["SpellCritChance"], row["AttackCritChance"]
            if spell and attack and spell != attack:
                flag("review", "multiple_critical_chances", level=level, spell=spell, attack=attack)
            else:
                check("critical_strike_chance", level, (spell or attack) / 100, default="0")
        if effect := timing.get(level):
            columns = effect.keys()
            for column, field, scale in (
                ("Cooldown", "cooldown", 1000),
                ("AttackTime", "attack_time", 1000),
                ("StoredUses", "stored_uses", 1),
                ("VaalSouls", "vaal_souls_requirement", 1),
                ("VaalStoredUses", "vaal_stored_uses", 1),
                ("SoulGainPreventionDuration", "vaal_soul_gain_prevention_time", 1000),
            ):
                if column in columns:
                    check(field, level, effect[column] / scale, default="0")
            if support:
                check("cost_multiplier", level, effect["CostMultiplier"])
            check(
                "attack_speed_multiplier",
                level,
                100 + effect["AttackSpeedMultiplier"],
                default="100",
            )
            check("spirit_reservation_flat", level, effect["Reservation"], default="0")
            amounts = effect["CostAmounts"]
            if len(amounts) != len(cost_types) or any(amount is None for amount in amounts):
                if level in playable:
                    mismatched_cost_shape.append(level)
            else:
                price = levels[level].get("cost_amounts") or static_value("cost_amounts") or ""
                actual = price.split(",") if price else []
                if len(actual) != len(amounts) or not all(
                    _numeric(cell, amount) for cell, amount in zip(actual, amounts, strict=True)
                ):
                    mismatches.setdefault("cost_amounts", []).append(
                        {"level": level, "expected": amounts, "actual": price}
                    )
    for field, rows in mismatches.items():
        flag("error", "wrong_progression_value", field=field, rows=rows)
    if mismatched_cost_shape:
        flag("review", "unresolved_cost_vector", levels=mismatched_cost_shape)
    return findings


def check_stats(
    args: Mapping[str, str],
    owner: DatRecord | None,
    primary: Mapping[int, DatRecord],
    quality: Sequence[DatRecord],
    *,
    fixed_level: int | None = None,
) -> list[dict[str, object]]:
    """Check both directions, including omitted stats and level-zero (static) values."""
    findings: list[dict[str, object]] = []

    def flag(check: str, **detail: object) -> None:
        findings.append({"severity": "error", "check": check, **detail})

    def read(table: str) -> dict[int, dict[str, str]]:
        groups: dict[int, dict[str, str]] = {}
        for group, slot, stat, amount in gem_table_rows(table, args.get(table, ""))[1:]:
            values = groups.setdefault(int(group), {})
            if stat in values:
                flag("duplicate_stat", table=table, group=group, stat=stat)
            if int(slot) != len(values) + 1:
                flag("wrong_stat_slot", table=table, group=group, slot=slot)
            values[stat] = amount
        return groups

    def compare(table, group, expected, actual):
        for stat in sorted(expected.keys() | actual.keys()):
            # The wiki projection omits zero contributions, but a reported zero
            # still needs a matching source stat. Never default an unknown ID to 0.
            if expected.get(stat) == 0 and stat not in actual:
                continue
            if not _numeric(actual.get(stat), expected.get(stat)):
                flag(
                    "wrong_stat_value",
                    table=table,
                    group=group,
                    stat=stat,
                    expected=expected.get(stat),
                    actual=actual.get(stat),
                )

    def pairs(row, ids, amounts):
        stats, values = row[ids], row[amounts]
        if len(stats) != len(values) or None in stats or None in values:
            findings.append(
                {
                    "severity": "review",
                    "check": "unresolved_stat_vector",
                    "field": ids,
                    "stats": len(stats),
                    "values": len(values),
                }
            )
        return zip(stats, values, strict=False)

    stats = read("gem_stats")
    static = stats.pop(0, {})
    if owner is not None:
        implicit = Counter(game_id(stat) for stat in owner["ImplicitStats"] if stat is not None)
        if duplicates := sorted(stat for stat, count in implicit.items() if count > 1):
            findings.append(
                {"severity": "review", "check": "repeated_implicit_flags", "stats": duplicates}
            )
        pairs(owner, "ConstantStats", "ConstantStatsValues")
        for level in (fixed_level,) if fixed_level is not None else range(1, 21):
            if level not in primary:
                break
            row = primary[level]
            pairs(row, "FloatStats", "BaseResolvedValues")
            pairs(row, "AdditionalStats", "AdditionalStatsValues")
            dynamic = stats.pop(level, {})
            for stat in sorted(static.keys() & dynamic.keys()):
                flag("duplicate_stat", table="gem_stats", group=level, stat=stat)
            compare("gem_stats", level, stat_values(owner, row), static | dynamic)
    if stats or (static and (fixed_level or 1) not in primary):
        flag("stats_outside_projection", levels=sorted(stats), static=bool(static))

    # Only the standard quality vector belongs in the numeric wiki group.
    # Alternate stats have their own targets and may contribute tooltip text.
    bonuses: dict[str, int] = {}
    for row in quality:
        pairs(row, "AltStats", "AltStatValuesPermille")
        for stat, value in pairs(row, "Stats", "StatsValuesPermille"):
            if stat is not None and value is not None:
                key = game_id(stat)
                if key in bonuses:
                    flag("ambiguous_quality_stat", stat=key)
                bonuses[key] = value
    exported = read("gem_quality_stats")
    compare("gem_quality_stats", 1, bonuses, exported.pop(1, {}))
    if exported:
        flag("unexpected_quality_groups", groups=sorted(exported))
    return findings


def internal_reason(variant: DatRecord) -> str | None:
    """Keep placeholders inspectable without proposing them as public wiki pages."""
    granted = variant["GrantedEffect"]
    effect = game_id(granted)
    if effect == "DoLiterallyNothingPlayer":
        return "Placeholder effect"
    if effect == "UnusablePlayer":
        return "Removed skill"
    if effect in {"PlaytestAttack", "PlaytestSlam", "PlaytestSpell"}:
        return "Playtest skill"
    active = granted["ActiveSkill"]
    description = active["Description"] if active is not None else variant["SupportText"]
    if description and description.startswith(("[DNT", "[UNUSED")):
        return "Primary description marked internal by the client"
    return None


def check_description(arguments: Mapping[str, str], description: str) -> list[dict[str, object]]:
    """Some gems describe their entire effect through translated stat lines."""
    actual = arguments.get("gem_description", "").strip().replace("{{!}}", "|")
    expected = process_keywords(description or "").strip()
    if expected != actual:
        return [
            {
                "severity": "error",
                "check": "wrong_description",
                "expected": expected,
                "actual": actual,
            }
        ]
    if not expected and not any(
        _SECTIONS.fullmatch(key) and text.strip() for key, text in arguments.items()
    ):
        return [{"severity": "review", "check": "no_description"}]
    return []


def variant_findings(source, arguments, gem, variant):
    effect = variant["GrantedEffect"]
    owner = effect["StatSet"]
    primary = (
        level_axis(
            source._index_for("GrantedEffectStatSetsPerLevel.dat64", "StatSet").get(owner, ()),
            "GemLevel",
        )
        if owner is not None
        else {}
    )
    timing = level_axis(
        source._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect").get(effect, ()), "Level"
    )
    xp = gem["ItemExperienceType"]
    experience = (
        level_axis(
            source._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType").get(xp, ()),
            "ItemCurrentLevel",
        )
        if xp is not None
        else {}
    )
    fixed = None if effect["IsSupport"] else single_gem_level(xp, experience, timing, primary)
    if fixed:
        primary = {fixed.number: fixed.stats}
    fixed_level = fixed.number if fixed else None
    findings = check_progression(
        arguments,
        fixed_level=fixed_level,
        primary=primary,
        timing=timing,
        experience=experience,
        cost_types=[game_id(cost) for cost in effect["CostTypes"]],
        attributes={"strength": gem["Str"], "dexterity": gem["Dex"], "intelligence": gem["Int"]},
        tier=gem["CraftingLevel"],
        support=effect["IsSupport"],
    )
    secondary = [
        game_id(other) for other in variant["AdditionalGrantedEffects"] if other is not None
    ]
    actual = [
        part.strip()
        for part in arguments.get("additional_skill_ids", "").split(",")
        if part.strip()
    ]
    if actual != secondary or not _numeric(arguments.get("gem_tier"), gem["CraftingLevel"]):
        findings.append(
            {
                "severity": "error",
                "check": "wrong_effect_links_or_tier",
                "expected_secondary": secondary,
                "actual_secondary": actual,
                "expected_tier": gem["CraftingLevel"],
                "actual_tier": arguments.get("gem_tier"),
            }
        )
    expected_cast = None if effect["IsSupport"] else effect["CastTime"] / 1000
    if (arguments.get("is_support") == "True") != effect["IsSupport"] or not _numeric(
        arguments.get("cast_time"), expected_cast
    ):
        findings.append(
            {
                "severity": "error",
                "check": "wrong_support_or_cast_time",
                "expected_cast_time": expected_cast,
                "actual": arguments.get("cast_time"),
            }
        )
    active = effect["ActiveSkill"]
    for granted in (effect, *variant["AdditionalGrantedEffects"]):
        if granted is None or not is_command(granted):
            continue
        target = command_target(source.rr, granted)
        if target is None:
            findings.append(
                {
                    "severity": "review",
                    "check": "unresolved_minion_command",
                    "command": game_id(granted),
                }
            )
        elif granted == effect:
            active = target["ActiveSkill"]
    description = "<br>".join(active["Description"].splitlines()) if active is not None else ""
    if not description and effect["IsSupport"]:
        description = variant["SupportText"]
    with use_data_context(source.data_context):
        findings.extend(check_description(arguments, description))
    if re.search(r"\{\d+\}", arguments["name"]):
        findings.append({"severity": "review", "check": "unresolved_name_placeholder"})
    sections = [text for key, text in arguments.items() if _SECTIONS.fullmatch(key)]
    if any(
        "[DNT" in value or "[UNUSED" in value or "<<" in value
        for key, value in arguments.items()
        if key.startswith(("skill_section", "quality_type", "gem_description", "active_skill_name"))
    ):
        findings.append({"severity": "review", "check": "unlocalized_tooltip"})
    quality = source._index_for("GrantedEffectQualityStats.dat64", "GrantedEffectsKey").get(
        effect, ()
    )
    if not arguments.get("quality_type1_stat_text") and any(
        any(row["StatsValuesPermille"]) or any(row["AltStatValuesPermille"]) for row in quality
    ):
        findings.append({"severity": "review", "check": "quality_has_no_display_text"})
    counts = Counter(
        line for block in sections for line in {line.strip() for line in block.splitlines()}
    )
    if repeated := sorted(line for line, count in counts.items() if count > 1 and line):
        findings.append(
            {"severity": "review", "check": "repeated_section_lines", "lines": repeated}
        )
    owners = {
        game_id(stat_set)
        for granted in (effect, *variant["AdditionalGrantedEffects"])
        if granted is not None
        for stat_set in (granted["StatSet"], *granted["AdditionalStatSets"])
        if stat_set is not None and not hidden_stat_set(stat_set)
    }
    if len(owners) > 1 and len(sections) < len(owners):
        findings.append(
            {
                "severity": "review",
                "check": "fewer_sections_than_stat_owners",
                "owners": sorted(owners),
                "sections": len(sections),
            }
        )
    findings.extend(check_stats(arguments, owner, primary, quality, fixed_level=fixed_level))
    return findings
