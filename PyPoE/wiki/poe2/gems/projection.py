"""One pass over the client to build checked gem records and rendered variants."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace

from PyPoE import __version__
from PyPoE.game.formats.dat import DatRecord
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.batch_jobs import BuilderCommand
from PyPoE.wiki.poe2.gems.checks import internal_reason, missing_fields, variant_findings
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
from PyPoE.wiki.poe2.gems.source import renders_gem_style
from PyPoE.wiki.poe2.parser import DataContext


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


def project_gems(
    context: DataContext,
    *,
    debug: bool = False,
    quiet: bool = True,
    progress: Callable[[str], None] | None = None,
    on_export: Callable[[str, str, set[str], str], None] | None = None,
) -> GemBuild:
    """Pass optional observers for progress and the disposable command cache."""
    from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition

    args = SimpleNamespace(
        debug=debug,
        quiet=quiet,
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
        if len(records) >= next_progress and progress is not None:
            progress(f"  {len(records):,} records processed")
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
                    if "[DNT" in variant["Name"] or not renders_gem_style(gem, variant):
                        continue
                    key = game_id(variant)
                    if key in variants:
                        raise ValueError(f"Ambiguous source variant {key}")
                    variants[key] = (gem, variant)
            # Scope source evidence to this base. Different variants can have
            # the same granted effect or use different subsets of its stats.
            args.section_sources = {}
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
                rendered_text = text.rstrip()
                rendered.append(rendered_text)
                arguments = article_fields(text)
                if arguments.get("gem_format") != str(GEM_FORMAT):
                    raise ValueError("Expected the compact gem format")
                effect = arguments.get("skill_id")
                identity = arguments.get("metadata_id") or arguments.get("base_item_id")
                findings: list[dict[str, object]] = []
                if changed := missing_fields(packed, arguments):
                    findings.append(
                        {"severity": "error", "check": "wikitext_round_trip", "fields": changed}
                    )
                if identity != metadata or arguments.get("class_id") != cls:
                    findings.append(
                        {"severity": "error", "check": "wrong_identity", "actual": identity}
                    )
                variant_id = None
                internal = None
                decoded = None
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
                    internal = internal_reason(variant)
                    decoded = decode_gem(arguments)
                    findings.extend(
                        variant_findings(
                            source, decoded, gem, variant, args.section_sources.get(variant_id, {})
                        )
                    )
                identity_key = (metadata, variant_id)
                if identity_key in text_by_variant:
                    raise ValueError(f"Duplicate export {identity_key}")
                text_by_variant[identity_key] = rendered_text
                record: Record = {
                    "name": arguments["name"],
                    "id": metadata,
                    "effect": effect,
                    "variant": variant_id,
                    "fields": (
                        projection_fields(arguments) if decoded is None else decoded_fields(decoded)
                    ),
                    "game_class": cls,
                    "findings": findings,
                }
                if internal:
                    record["internal_reason"] = internal
                records.append(record)
            if on_export is not None:
                # Only a selectable variant can shadow another base name in the export cache.
                names = {name.casefold(), gem_name(name).casefold()}
                names.update(
                    gem_name(v["Name"]).casefold() for _, v in variants.values() if v["Name"]
                )
                on_export(metadata, name, names, "\n\n".join(rendered))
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
    return GemBuild(records, text_by_variant, counts, skipped, args.skill_diagnostics.total())
