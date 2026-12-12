"""Check every named PoE 2 gem projection against its pinned client records."""

import argparse
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from PyPoE import __version__
from PyPoE.cli import gem_cache
from PyPoE.cli.arguments import file_or_stdout
from PyPoE.cli.console import console
from PyPoE.cli.data_paths import resolve_data_root
from PyPoE.cli.fetch import pinned_index_sha256
from PyPoE.game.constants.poe2 import GEM_STYLES
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2.gem_comparison import (
    AUDIT_VERSION,
    Record,
    compare_audits,
    normalize_stat_text,
    projection_fields,
    validate_baseline,
)
from PyPoE.wiki.poe2.gem_infobox import (
    GEM_CLASSES,
    GEM_FORMAT,
    GEM_ITEM_CLASSES,
    GEM_TABLES,
    decode_gem,
    gem_name,
    gem_table_rows,
)
from PyPoE.wiki.poe2.gem_review import article_fields
from PyPoE.wiki.poe2.minion_commands import command_target, is_command
from PyPoE.wiki.poe2.parser import DataContext, process_keywords, use_data_context
from PyPoE.wiki.poe2.runner import BuilderCommand
from PyPoE.wiki.poe2.skill_stats import hidden_stat_set, level_axis, single_gem_level, stat_values

_SECTIONS = re.compile(r"skill_section[1-9]\d*_text\Z")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE",
        help="Save JSON or use -o - for JSON on stdout (default: summary)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        metavar="REPORT.json",
        help="Compare with a previous error-free gem audit",
    )
    parser.add_argument(
        "--fail-on-change",
        action="store_true",
        help="Exit nonzero on any difference from --baseline",
    )
    parser.set_defaults(func=audit, needs_config=True)


def _canonical(value: str, key: str) -> object:
    # MediaWiki expands this escape back to a literal pipe after separating arguments.
    value = value.replace("{{!}}", "|")
    if key in GEM_TABLES:
        rows = gem_table_rows(key, value)
        return sorted(rows) if key == "gem_stats" else rows
    if _SECTIONS.fullmatch(key):
        return [line.strip() for line in value.strip().splitlines()]
    return normalize_stat_text(key, value.strip())


def _missing_fields(data: Mapping[str, object], arguments: Mapping[str, str]) -> list[str]:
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


def _internal_reason(variant: DatRecord) -> str | None:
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


def _variant_findings(source, arguments, gem, variant):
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


@dataclass(slots=True)
class GemBuild:
    records: list[Record]
    text: dict[tuple[str, str | None], str]
    counts: Counter[str]
    skipped: int

    def report(self, patch: str, language: str, digest: str) -> dict[str, object]:
        return {
            "audit_version": AUDIT_VERSION,
            "build": patch,
            "bundle_index_sha256": digest,
            "pypoe_version": __version__,
            "language": language,
            "excluded_internal_or_unnamed": self.skipped,
            "counts": dict(self.counts),
            "records": self.records,
        }


def project_gems(
    context: DataContext, args: argparse.Namespace, version: str | None = None
) -> GemBuild:
    """One client pass for the audit, command cache and release planner."""
    from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition

    args.gem_inventory = args.include_gems = True
    args.store_images = args.english_file_link = False
    args.format = "template"
    exports: dict[str, str] = {}
    aliases: Counter[str] = Counter()
    text_by_variant: dict[tuple[str, str | None], str] = {}
    command = BuilderCommand(ItemsParser, ItemsParser._export)
    source = command.open(".", args, context)
    args.skill_diagnostics = Counter()
    records: list[Record] = []
    next_progress = 250
    skipped = 0
    gem_index = source.rr["SkillGems.dat64"].index["BaseItemType"]
    for base in source.rr["BaseItemTypes.dat64"]:
        cls, name = game_id(base["ItemClass"]), base["Name"]
        gems = gem_index.get(base.rowid, ())
        if cls not in GEM_ITEM_CLASSES and not gems:
            continue
        if not name or "[DNT" in name or "[UNUSED" in name:
            skipped += 1
            continue
        if len(records) >= next_progress and sys.stderr.isatty():
            console(f"  {len(records):,} records processed", raw=True)
            next_progress += 250
        metadata = game_id(base)
        try:
            if gems and cls not in GEM_CLASSES:
                raise ValueError(f"Unsupported SkillGems item class {cls!r}")
            variants: dict[str, tuple[DatRecord, DatRecord]] = {}
            for gem in gems:
                for variant in gem["GemEffects"]:
                    if variant is None or variant["GrantedEffect"] is None:
                        raise ValueError("Unresolved gem variant or granted effect")
                    if "[DNT" in variant["Name"]:
                        continue
                    if gem["IsVaalVariant"] and variant["ItemColor"] != GEM_STYLES.DEFAULT:
                        continue
                    key = game_id(variant)
                    if key in variants:
                        raise ValueError(f"Ambiguous source variant {key}")
                    variants[key] = (gem, variant)
            pages = command.build(source, args, [base])
            rendered = []
            if not pages:
                raise ValueError("No generated infobox")
            seen = set()
            for page in pages:
                if not isinstance(page.text, ItemWikiCondition):
                    raise ValueError("Expected an Item infobox")
                packed = page.text.data
                text = page.render()
                rendered.append(text.rstrip())
                arguments = article_fields(text)
                if arguments.get("gem_format") != str(GEM_FORMAT):
                    raise ValueError("Expected the compact gem format")
                effect = arguments.get("skill_id")
                identity = arguments.get("metadata_id") or arguments.get("base_item_id")
                findings: list[dict[str, object]] = []
                if changed := _missing_fields(packed, arguments):
                    findings.append(
                        {"severity": "error", "check": "wikitext_round_trip", "fields": changed}
                    )
                if identity != metadata or arguments.get("class_id") != cls:
                    findings.append(
                        {"severity": "error", "check": "wrong_identity", "actual": identity}
                    )
                variant_id = None
                internal = None
                if cls in GEM_CLASSES:
                    if effect is None:
                        raise ValueError("Missing skill_id")
                    variant_id = arguments["gem_effect_id"]
                    gem, variant = variants[variant_id]
                    if effect != game_id(variant["GrantedEffect"]) or arguments["name"] != gem_name(
                        variant["Name"] or name
                    ):
                        raise ValueError(f"Wrong granted effect or name for {variant_id}")
                    seen.add(variant_id)
                    internal = _internal_reason(variant)
                    findings.extend(_variant_findings(source, decode_gem(arguments), gem, variant))
                identity_key = (metadata, variant_id)
                if identity_key in text_by_variant:
                    raise ValueError(f"Duplicate export {identity_key}")
                text_by_variant[identity_key] = text.rstrip()
                record: Record = {
                    "name": arguments["name"],
                    "id": metadata,
                    "effect": effect,
                    "variant": variant_id,
                    "fields": projection_fields(arguments),
                    "game_class": cls,
                    "findings": findings,
                }
                if internal:
                    record["internal_reason"] = internal
                records.append(record)
            if version:
                # A variant can shadow another base name, even if it is not exported.
                names = {name.casefold(), gem_name(name).casefold()}
                for gem in gems:
                    names.update(
                        gem_name(v["Name"]).casefold() for v in gem["GemEffects"] if v and v["Name"]
                    )
                aliases.update(gem_cache.query_key(n) for n in names)
                joined = "\n\n".join(rendered)
                exports[gem_cache.query_key(metadata)] = joined
                exports[gem_cache.query_key(name)] = joined
                exports[gem_cache.query_key(gem_name(name))] = joined
            if missing := variants.keys() - seen:
                raise ValueError(f"Missing variants: {sorted(missing)}")
        except Exception as exc:
            records.append(
                {
                    "name": name,
                    "id": metadata,
                    "effect": None,
                    "variant": None,
                    "game_class": cls,
                    "findings": [
                        {
                            "severity": "error",
                            "check": "projection_failed",
                            "message": f"{type(exc).__name__}: {exc}",
                        }
                    ],
                }
            )
    if not any(item["game_class"] in GEM_CLASSES for item in records):
        raise ValueError("No named skill gems in this build; cannot audit the export")
    counts: Counter[str] = Counter()
    for item in records:
        statuses = {finding["severity"] for finding in item["findings"]}
        if "error" in statuses:
            status = "error"
        elif item.get("internal_reason"):
            status = "internal"
        else:
            status = "review" if statuses else "checked"
        item["status"] = status
        counts[status] += 1
    if version and not counts["error"]:
        gem_cache.store(
            Path(context.base_path),
            version,
            {key: text for key, text in exports.items() if aliases[key] < 2},
        )
    return GemBuild(records, text_by_variant, counts, skipped)


def audit(args: argparse.Namespace) -> int:
    path = file_or_stdout(args.output)
    language = get_language()
    baseline = None
    if args.baseline is not None:
        previous = args.baseline.expanduser()
        if path and previous.resolve() == path.resolve():
            raise ValueError("The audit output must be separate from --baseline")
        baseline = json.loads(previous.read_text(encoding="utf-8"))
        validate_baseline(baseline, language)
    elif args.fail_on_change:
        raise ValueError("--fail-on-change requires --baseline")
    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    console(f"Checking PoE 2 gems · {args.patch.value} · {language}", raw=True)
    digest = pinned_index_sha256(root, args.patch)
    version = None if args.data_dir else gem_cache.fingerprint(root, args.patch.value, language)
    context = DataContext(str(root), language, args.patch)
    build = project_gems(context, args, version)
    records, counts = build.records, build.counts
    report = build.report(args.patch.value, context.language, digest)
    changed = False
    if baseline is not None:
        diff = compare_audits(baseline, records)
        report["comparison"] = diff
        changed = any(diff[key] for key in ("added", "removed", "changed"))
        console(
            f"Since {diff['build']}: {len(diff['added'])} added, {len(diff['removed'])} removed, {len(diff['changed'])} changed."
        )
    status = int(bool(counts["error"]) or (args.fail_on_change and changed))
    if args.output == Path("-"):
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return status
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(path) as output:
            output.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    print(
        f"PoE 2 {args.patch.value} · {len(records):,} gems · {counts['checked']:,} checked · {counts['internal']} internal · {counts['review']} to review · {counts['error']} errors"
    )
    reasons = Counter(
        str(finding["check"])
        for item in records
        if item["status"] == "review"
        for finding in item["findings"]
        if finding["severity"] == "review"
    )
    labels = {
        "fewer_sections_than_stat_owners": "Fewer visible sections than stat sets",
        "no_description": "Missing description",
        "repeated_section_lines": "Repeated lines across sections",
    }
    if reasons:
        print("Most common findings (may overlap):")
        for reason, count in reasons.most_common(3):
            print(f"  {count:>4}  {labels.get(reason, reason.replace('_', ' ').capitalize())}")
    if args.skill_diagnostics and not args.debug:
        console(
            f"{args.skill_diagnostics.total()} rendering warnings. Use --debug for details.",
            raw=True,
        )
    for item in records:
        for finding in item["findings"]:
            if finding["severity"] == "error":
                print(
                    f"  {item['name']} ({item['id']}): {finding.get('message', finding['check'])}"
                )
    if path:
        print(f"Report: {path}")
    elif counts["review"]:
        print("Add -o audit.json to save all findings.")
    return status
