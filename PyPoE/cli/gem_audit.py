"""Check every named PoE 2 gem projection against its pinned client records."""

import argparse
import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NotRequired, TypedDict

from PyPoE import __version__
from PyPoE.cli.console import console
from PyPoE.cli.data_paths import PatchVersion, resolve_data_root
from PyPoE.cli.fetch import sha256
from PyPoE.game.constants.poe2 import GEM_STYLES
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.simulation.poe2_formulas import gem_stat_requirement
from PyPoE.game.storage.bundle import Index
from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2.gem_infobox import GEM_CLASSES, GEM_ITEM_CLASSES
from PyPoE.wiki.poe2.gem_review import article_fields
from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.runner import BuilderCommand
from PyPoE.wiki.poe2.skill_stats import level_axis, stat_values

_SECTIONS = re.compile(r"skill_section[1-9]\d*_text\Z")


class Record(TypedDict):
    name: str
    id: str
    effect: str | None
    game_class: str
    findings: list[dict[str, object]]
    status: NotRequired[str]


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--patch", type=PatchVersion.parse, required=True, metavar="BUILD")
    parser.add_argument("--data-dir", metavar="DIR", help="Use a complete local client of BUILD")
    parser.add_argument("-o", "--output", type=Path, required=True, metavar="REPORT.json")
    parser.set_defaults(
        func=audit,
        needs_config=True,
        gem_inventory=True,
        include_gems=True,
        store_images=False,
        english_file_link=False,
        format="template",
    )


def _rows(block: str) -> list[list[str]]:
    return [[cell.strip() for cell in row.split(";")] for row in block.splitlines() if row.strip()]


def _canonical(value: str, key: str) -> object:
    # MediaWiki expands this escape back to a literal pipe after separating arguments.
    value = value.replace("{{!}}", "|")
    if key in {"gem_levels", "gem_stats"}:
        return _rows(value)
    if _SECTIONS.fullmatch(key):
        return [line.strip() for line in value.strip().splitlines()]
    return value.strip()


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
        return math.isclose(float(value), float(str(expected)), abs_tol=1e-8, rel_tol=1e-6)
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
) -> list[dict[str, object]]:
    """Check the compact projection against the keyed DAT axes, not another export."""
    findings: list[dict[str, object]] = []

    def flag(severity: str, check: str, **detail: object) -> None:
        findings.append({"severity": severity, "check": check, **detail})

    table = _rows(args.get("gem_levels", ""))
    levels = {int(row[0]): dict(zip(table[0], row, strict=True)) for row in table[1:]}
    first_gap = next((level for level in range(1, 21) if level not in primary), 21)
    expected = set(range(1, first_gap))
    if set(levels) != expected or len(levels) != len(table[1:]):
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
        if not support and max(1, tier) <= level <= 20
    ):
        flag("review", "effect_only_playable_rows", levels=extra)

    mismatches: dict[str, list[dict[str, object]]] = {}

    def check(field: str, level: int, want: object, *, default: str | None = None) -> None:
        actual = levels[level].get(field) or args.get("static_" + field) or default
        if not _numeric(actual, want):
            mismatches.setdefault(field, []).append(
                {"level": level, "expected": want, "actual": actual}
            )

    mismatched_cost_shape = []
    cost_types_text = [
        part.strip() for part in args.get("static_cost_types", "").split(",") if part.strip()
    ]
    if cost_types_text != list(cost_types):
        flag("error", "wrong_cost_types", expected=list(cost_types), actual=cost_types_text)
    for level in sorted(expected & levels.keys()):
        if xp := experience.get(level):
            if not support:
                check("level_requirement", level, xp["Level"])
                for attribute, coefficient in attributes.items():
                    if coefficient:
                        check(
                            attribute + "_requirement",
                            level,
                            gem_stat_requirement(xp["Level"], coefficient),
                        )
        check(
            "damage_multiplier", level, 100 + primary[level]["BaseMultiplier"] / 100, default="100"
        )
        if effect := timing.get(level):
            check(
                "attack_speed_multiplier",
                level,
                100 + effect["AttackSpeedMultiplier"],
                default="100",
            )
            check("spirit_reservation_flat", level, effect["Reservation"], default="0")
            if cost_types:
                amounts = effect["CostAmounts"]
                if len(amounts) != len(cost_types) or any(amount is None for amount in amounts):
                    if level in playable:
                        mismatched_cost_shape.append(level)
                else:
                    price = (
                        levels[level].get("cost_amounts") or args.get("static_cost_amounts") or ""
                    )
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
    findings = check_progression(
        arguments,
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
    sections = [text for key, text in arguments.items() if _SECTIONS.fullmatch(key)]
    if any(
        "[DNT" in value or "[UNUSED" in value
        for value in (arguments.get("gem_description", ""), *sections)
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
    if (secondary or effect["AdditionalStatSets"]) and len(sections) < 2:
        findings.append({"severity": "review", "check": "fewer_sections_than_stat_owners"})
    if owner is not None:
        cached: dict[int, Mapping[str, object]] = {}
        for level, _, stat, amount in _rows(arguments.get("gem_stats", ""))[1:]:
            if level == "0" or (row := primary.get(int(level))) is None:
                continue
            at = int(level)
            if at not in cached:
                cached[at] = stat_values(owner, row)
            if not _numeric(amount, cached[at].get(stat)):
                findings.append(
                    {
                        "severity": "review",
                        "check": "stat_requires_interpretation",
                        "level": int(level),
                        "stat": stat,
                        "expected": cached[at].get(stat),
                        "actual": amount,
                    }
                )
    return findings


def audit(args: argparse.Namespace) -> int:
    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    digest = sha256(root / Index.PATH)
    context = DataContext(str(root), get_language(), args.patch)
    command = BuilderCommand(ItemsParser, ItemsParser._export)
    source = command.open(".", args, context)
    records: list[Record] = []
    skipped = 0
    for base in source.rr["BaseItemTypes.dat64"]:
        cls, name = game_id(base["ItemClass"]), base["Name"]
        if cls not in GEM_ITEM_CLASSES:
            continue
        if not name or "[DNT" in name or "[UNUSED" in name:
            skipped += 1
            continue
        metadata = game_id(base)
        variants: dict[tuple[str, str], tuple[DatRecord, DatRecord]] = {}
        for gem in source.rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid, ()):
            for variant in gem["GemEffects"]:
                if variant is None or variant["GrantedEffect"] is None or "[DNT" in variant["Name"]:
                    continue
                if gem["IsVaalVariant"] and variant["ItemColor"] != GEM_STYLES.DEFAULT:
                    continue
                variants[variant["Name"] or name, game_id(variant["GrantedEffect"])] = (
                    gem,
                    variant,
                )
        try:
            pages = command.build(source, args, [base])
            if not pages:
                raise ValueError("No generated infobox")
            seen = set()
            for page in pages:
                if not isinstance(page.text, ItemWikiCondition):
                    raise ValueError("Expected an Item infobox")
                packed = page.text.data
                arguments = article_fields(page.render())
                if arguments.get("gem_format") != "1":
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
                if cls in GEM_CLASSES:
                    if effect is None:
                        raise ValueError("Missing skill_id")
                    key = (arguments["name"], effect)
                    gem, variant = variants[key]
                    if key in seen:
                        raise ValueError(f"Duplicate export {key}")
                    seen.add(key)
                    findings.extend(_variant_findings(source, arguments, gem, variant))
                records.append(
                    {
                        "name": arguments["name"],
                        "id": metadata,
                        "effect": effect,
                        "game_class": cls,
                        "findings": findings,
                    }
                )
            if missing := variants.keys() - seen:
                raise ValueError(f"Missing variants: {sorted(missing)}")
        except Exception as exc:
            records.append(
                {
                    "name": name,
                    "id": metadata,
                    "effect": None,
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
    counts: Counter[str] = Counter()
    for item in records:
        statuses = {finding["severity"] for finding in item["findings"]}
        status = "error" if "error" in statuses else "review" if statuses else "checked"
        item["status"] = status
        counts[status] += 1
    report = {
        "audit_version": 1,
        "build": args.patch.value,
        "bundle_index_sha256": digest,
        "pypoe_version": __version__,
        "language": context.language,
        "excluded_internal_or_unnamed": skipped,
        "counts": dict(counts),
        "records": records,
    }
    path = args.output.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as output:
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    console(
        f"Gem audit: {counts['checked']} checked, {counts['review']} to review, {counts['error']} errors. {path}"
    )
    return int(bool(counts["error"]))
