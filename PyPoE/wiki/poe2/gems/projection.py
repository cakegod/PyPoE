"""One pass over the client to build checked gem records and rendered variants."""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from PyPoE import __version__
from PyPoE.export.context import DataContext
from PyPoE.export.draft import Draft
from PyPoE.export.jobs import BuilderCommand
from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.dat import DatRecord
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.gems.checks import (
    finding_label,
    internal_reason,
    missing_fields,
    variant_findings,
)
from PyPoE.wiki.poe2.gems.comparison import (
    AUDIT_VERSION,
    Record,
    decoded_fields,
    projection_fields,
)
from PyPoE.wiki.poe2.gems.infobox import (
    GEM_CLASSES,
    GEM_FORMAT,
    GEM_ITEM_CLASSES,
    decode_gem,
    gem_name,
)
from PyPoE.wiki.poe2.gems.source import gem_name_matches, renders_gem_style, select_gem


@dataclass(slots=True)
class GemBuild:
    records: list[Record]
    text: dict[tuple[str, str | None], str]
    counts: Counter[str]
    skipped: int
    rendering_warnings: int = 0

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


def source_variants(gems: Iterable[DatRecord]) -> dict[str, tuple[DatRecord, DatRecord]]:
    """Key selectable source rows by variant, never by display name or granted effect."""
    variants: dict[str, tuple[DatRecord, DatRecord]] = {}
    for gem in gems:
        for variant in gem["GemEffects"]:
            if variant is None or variant["GrantedEffect"] is None:
                raise ValueError("Unresolved gem variant or granted effect")
            if "[DNT" in variant["Name"] or not renders_gem_style(gem, variant):
                continue
            key = game_id(variant)
            if key in variants:
                raise ValueError(f"Ambiguous source variant {key}")
            variants[key] = (gem, variant)
    return variants


def check_gem_page(
    source, base: DatRecord, variants, page: Draft, section_sources
) -> tuple[Record, str]:
    """Validate a single rendered infobox for both bulk and selected exports."""

    metadata, cls, name = game_id(base), game_id(base["ItemClass"]), base["Name"]
    if page.topic != "gems" or page.fields is None:
        raise ValueError("Expected an Item infobox")
    packed = page.fields
    text = page.text
    rendered_text = text.rstrip()
    arguments = article_fields(text)
    if arguments.get("gem_format") != str(GEM_FORMAT):
        raise ValueError("Expected the compact gem format")
    if not arguments.get("name"):
        raise ValueError(f"Missing gem name for {metadata}")
    effect = arguments.get("skill_id")
    identity = arguments.get("metadata_id") or arguments.get("base_item_id")
    findings: list[dict[str, object]] = []
    if page.hold:
        findings.append({"severity": "review", "check": "draft_hold", "message": page.hold})
    if changed := missing_fields(packed, arguments):
        findings.append({"severity": "error", "check": "wikitext_round_trip", "fields": changed})
    if identity != metadata or arguments.get("class_id") != cls:
        findings.append({"severity": "error", "check": "wrong_identity", "actual": identity})
    variant_id = None
    internal = None
    decoded = None
    if cls in GEM_CLASSES:
        if effect is None:
            raise ValueError("Missing skill_id")
        variant_id = arguments.get("gem_effect_id")
        if not variant_id or variant_id not in variants:
            raise ValueError(f"Unknown gem variant {variant_id!r} for {metadata}")
        gem, variant = variants[variant_id]
        if effect != game_id(variant["GrantedEffect"]) or arguments["name"] != gem_name(
            variant["Name"] or name
        ):
            raise ValueError(f"Wrong granted effect or name for {variant_id}")
        internal = internal_reason(variant)
        decoded = decode_gem(arguments)
        findings.extend(
            variant_findings(source, decoded, gem, variant, section_sources.get(variant_id))
        )
    record: Record = {
        "name": arguments["name"],
        "id": metadata,
        "effect": effect,
        "variant": variant_id,
        "fields": (projection_fields(arguments) if decoded is None else decoded_fields(decoded)),
        "game_class": cls,
        "findings": findings,
    }
    if variant_id and (evidence := section_sources.get(variant_id)) and evidence.untranslated:
        record["untranslated_stats"] = sorted(evidence.untranslated)
    if internal:
        record["internal_reason"] = internal
    return record, rendered_text


def project_gems(
    context: DataContext,
    *,
    debug: bool = False,
    progress: Callable[[str], None] | None = None,
    on_export: Callable[[str, str, set[str], str | None], None] | None = None,
    metadata_ids: set[str] | None = None,
) -> GemBuild:
    """Pass optional observers for progress and the disposable command cache."""
    from PyPoE.wiki.poe2.items import ItemsParser

    diagnostics: Counter[str] = Counter()
    section_sources = {}
    args = BuilderOptions(
        debug=debug,
        skill_diagnostics=diagnostics,
        section_sources=section_sources,
        patch=context.patch,
        gem_inventory=True,
        include_gems=True,
        store_images=False,
        english_file_link=False,
        format="template",
    )
    text_by_variant: dict[tuple[str, str | None], str] = {}
    command = BuilderCommand(ItemsParser, ItemsParser.export)
    source = command.open(".", args, context)
    records: list[Record] = []
    next_progress = 250
    skipped = 0
    gem_index = source.rr["SkillGems.dat64"].index["BaseItemType"]
    for base in source.rr["BaseItemTypes.dat64"]:
        if metadata_ids is not None and game_id(base) not in metadata_ids:
            continue
        cls, name = game_id(base["ItemClass"]), base["Name"]
        gems = gem_index.get(base.rowid, ())
        if cls not in GEM_ITEM_CLASSES and not gems:
            continue
        if not name or "[DNT" in name or "[UNUSED" in name:
            skipped += 1
            continue
        if len(records) >= next_progress and progress is not None:
            progress(f"  {len(records):,} records processed")
            next_progress += 250
        metadata = game_id(base)
        try:
            if gems and cls not in GEM_CLASSES:
                raise ValueError(f"Unsupported SkillGems item class {cls!r}")
            variants = source_variants(gems)
            # Scope source evidence to this base. Different variants can have
            # the same granted effect or use different subsets of its stats.
            section_sources.clear()
            pages = command.build(source, args, [base])
            rendered = []
            cacheable = True
            if not pages:
                raise ValueError("No generated infobox")
            seen = set()
            for page in pages:
                record, rendered_text = check_gem_page(
                    source, base, variants, page, section_sources
                )
                variant_id = record["variant"]
                if variant_id is not None:
                    seen.add(variant_id)
                if record["findings"] or record.get("internal_reason"):
                    cacheable = False
                rendered.append(rendered_text)
                identity_key = (metadata, variant_id)
                if identity_key in text_by_variant:
                    raise ValueError(f"Duplicate export {identity_key}")
                text_by_variant[identity_key] = rendered_text
                records.append(record)
            if missing := variants.keys() - seen:
                raise ValueError(f"Missing variants: {sorted(missing)}")
            if on_export is not None:
                # Only a selectable variant can shadow another base name in the export cache.
                names = {name.casefold(), gem_name(name).casefold()}
                names.update(
                    gem_name(v["Name"]).casefold() for _, v in variants.values() if v["Name"]
                )
                on_export(metadata, name, names, "\n\n".join(rendered) if cacheable else None)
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
    return GemBuild(records, text_by_variant, counts, skipped, diagnostics.total())


def _finding_text(finding) -> str:
    reason = finding.get("message") or finding_label(finding["check"])
    if owner := finding.get("owner"):
        reason += f" ({owner})"
    if levels := finding.get("levels"):
        reason += ": " + ", ".join(map(str, levels))
    return reason


def build_gem_drafts(
    command: BuilderCommand,
    source,
    args: BuilderOptions,
    *,
    on_review: Callable[[str], None],
):
    """Select the same variants for CLI export and the reusable TUI reader."""
    base, match_base = select_gem(source.rr, args.gem, args.effect)
    variants = source_variants(
        source.rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid, ())
    )
    # Select from the source, not the output being checked. An omitted or
    # mislabelled sibling must not turn a partial result into a cache hit.
    expected: set[str | None] = {
        key
        for key, (_, variant) in variants.items()
        if (not args.effect or game_id(variant["GrantedEffect"]) == args.effect)
        and (match_base or gem_name_matches(args.gem.casefold(), gem_name(variant["Name"]), base))
    }
    if not variants:
        expected.add(None)  # Uncut gems have no effect.
    evidence = {}
    args = replace(args, section_sources=evidence)
    pages = command.build(source, args, [base])
    selected: list[Draft] = []
    seen = set()
    for page in pages:
        if page.topic != "gems" or page.fields is None:
            raise ValueError("Gem builder did not produce Item arguments")
        data = page.fields
        key = data.get("gem_effect_id")
        if key in variants and key not in expected:
            continue
        record, _ = check_gem_page(source, base, variants, page, evidence)
        key = record["variant"]
        if key in seen or key not in expected:
            raise ValueError(f"Unexpected or duplicate gem variant {key!r}")
        seen.add(key)
        label = f"{record['name']} ({key or record['id']})"
        reasons = []
        if internal := record.get("internal_reason"):
            reasons.append(internal)
        for finding in record["findings"]:
            if finding["severity"] == "error":
                raise ValueError(f"{label}: {_finding_text(finding)}")
            reasons.append(_finding_text(finding))
        if reasons:
            page = replace(page, hold="; ".join(reasons))
            on_review(f"{label} · {page.hold}")
        selected.append(page)
    if not selected:
        raise ValueError(f"No exportable gem infobox for {args.gem!r}")
    if missing := expected - seen:
        raise ValueError(f"Missing gem variants: {sorted(map(str, missing))}")
    return base, selected
