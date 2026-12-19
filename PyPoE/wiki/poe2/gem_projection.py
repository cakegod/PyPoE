"""One pass over the client to build checked gem records and rendered variants."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Protocol, TypeGuard, cast

from PyPoE import __version__
from PyPoE.export.catalog import BuilderCommand, BuilderParser
from PyPoE.export.context import DataContext
from PyPoE.export.draft import Draft
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants.poe2 import GEM_STYLES
from PyPoE.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.item_fields import gem_effects
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.gems.checks import (
    finding_label,
    internal_reason,
    missing_fields,
    variant_findings,
)
from PyPoE.wiki.poe2.gems.comparison import (
    AUDIT_VERSION,
    Record,
    audit_status,
    decoded_fields,
)
from PyPoE.wiki.poe2.gems.infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    CompactGem,
    gem_name,
)
from PyPoE.wiki.poe2.gems.source import gem_name_matches, select_gem
from PyPoE.wiki.poe2.skill_stats import Row
from PyPoE.wiki.poe2.skills import SectionEvidence


class _GemSource(Protocol):
    rr: RelationalReader
    data_context: DataContext

    def index_for(self, table_name: str, column: str) -> IndexMap: ...
    def projectile_speed(self, effect: Row) -> str | None: ...


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _is_gem_source(value: object) -> TypeGuard[_GemSource]:
    return hasattr(value, "rr") and hasattr(value, "data_context")


def _require_gem_source(source: BuilderParser) -> _GemSource:
    if _is_gem_source(source):
        return source
    msg = "Gem builder did not return a compatible source"
    raise TypeError(msg)


def _row_text(row: Row, key: str) -> str:
    value = row.get(key)
    return value if isinstance(value, str) else ""


def _dat_rows(value: object) -> list[Row]:
    if isinstance(value, (DatRecord, Mapping)):
        return [value]
    if isinstance(value, IndexResult):
        return list(value)
    if _is_sequence(value):
        return [item for item in value if isinstance(item, (DatRecord, Mapping))]
    return []


@dataclass(slots=True)
class GemBuild:
    records: list[Record]
    text: dict[tuple[str, str | None], str]
    counts: Counter[str]
    skipped: int
    rendering_warnings: int = 0
    selected_metadata_ids: frozenset[str] | None = None

    def report(self, patch: str, language: str, digest: str) -> dict[str, object]:
        report: dict[str, object] = {
            "audit_version": AUDIT_VERSION,
            "build": patch,
            "bundle_index_sha256": digest,
            "pypoe_version": __version__,
            "language": language,
            "excluded_internal_or_unnamed": self.skipped,
            "counts": dict(self.counts),
            "records": self.records,
        }
        if self.selected_metadata_ids is not None:
            report["selected_metadata_ids"] = sorted(self.selected_metadata_ids)
        return report


def source_variants(gems: Iterable[Row]) -> dict[str, tuple[Row, Row]]:
    """
    Key selectable source rows by variant, never by display name or granted effect.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    variants: dict[str, tuple[Row, Row]] = {}
    for gem, variant in gem_effects(cast("Iterable[DatRecord]", gems), GEM_STYLES.DEFAULT):
        key = game_id(variant)
        if key in variants:
            msg = f"Ambiguous source variant {key}"
            raise ValueError(msg)
        variants[key] = (gem, variant)
    return variants


def check_gem_page(
    source: _GemSource,
    base: DatRecord,
    variants: Mapping[str, tuple[Row, Row]],
    page: Draft,
    section_sources: Mapping[str, SectionEvidence],
) -> tuple[Record, str]:
    """
    Validate a single rendered infobox for both bulk and selected exports.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """

    raw_name = base["Name"]
    metadata = game_id(base)
    cls = game_id(base["ItemClass"])
    name = raw_name if isinstance(raw_name, str) else ""
    if page.topic != "gems" or page.fields is None:
        msg = "Expected an Item infobox"
        raise ValueError(msg)
    packed = page.fields
    text = page.text
    rendered_text = text.rstrip()
    arguments = ArticleTemplate.generated(text).fields
    parsed = CompactGem.parse(arguments)
    if not arguments.get("name"):
        msg = f"Missing gem name for {metadata}"
        raise ValueError(msg)
    key = parsed.key
    effect = key.skill or None
    findings: list[dict[str, object]] = []
    if page.hold:
        findings.append({"severity": "review", "check": "draft_hold", "message": page.hold})
    if changed := missing_fields(packed, arguments):
        findings.append({"severity": "error", "check": "wikitext_round_trip", "fields": changed})
    if key.metadata != metadata or arguments.get("class_id") != cls:
        findings.append({"severity": "error", "check": "wrong_identity", "actual": key.metadata})
    variant_id = None
    internal = None
    if cls in GEM_CLASSES:
        variant_id = key.variant
        if not variant_id or variant_id not in variants:
            msg = f"Unknown gem variant {variant_id!r} for {metadata}"
            raise ValueError(msg)
        gem, variant = variants[variant_id]
        display = _row_text(variant, "Name") or name
        if effect != game_id(variant["GrantedEffect"]) or arguments["name"] != gem_name(display):
            msg = f"Wrong granted effect or name for {variant_id}"
            raise ValueError(msg)
        internal = internal_reason(variant)
        findings.extend(
            variant_findings(source, parsed.decoded, gem, variant, section_sources.get(variant_id))
        )
    record: Record = {
        "name": arguments["name"],
        "id": metadata,
        "effect": effect,
        "variant": variant_id,
        "fields": decoded_fields(parsed.decoded),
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
    """
    Pass optional observers for progress and the disposable command cache.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    from PyPoE.wiki.poe2.items import ItemsParser

    diagnostics: Counter[str] = Counter()
    section_sources: dict[str, SectionEvidence] = {}
    args = BuilderOptions(
        debug=debug,
        skill_diagnostics=diagnostics,
        section_sources=section_sources,
        patch=context.patch,
        item_scope="gems",
        store_images=False,
        english_file_link=False,
        format="template",
    )
    text_by_variant: dict[tuple[str, str | None], str] = {}
    command = BuilderCommand(ItemsParser, ItemsParser.export)
    source = command.open(".", args, context)
    gem_source = _require_gem_source(source)
    records: list[Record] = []
    next_progress = 250
    skipped = 0
    gem_index = gem_source.rr["SkillGems.dat64"].index["BaseItemType"]
    for base in gem_source.rr["BaseItemTypes.dat64"]:
        if metadata_ids is not None and game_id(base) not in metadata_ids:
            continue
        raw_name = base["Name"]
        cls = game_id(base["ItemClass"])
        name = raw_name if isinstance(raw_name, str) else ""
        gems = _dat_rows(gem_index.get(base.rowid))
        if cls not in GEM_ITEM_CLASSES and not gems:
            continue
        if not name or "[DNT" in name or "[UNUSED" in name:
            skipped += 1
            continue
        if len(records) >= next_progress and progress is not None:
            progress(f"  {len(records):,} records processed")
            next_progress += 250
        metadata = game_id(base)

        def project_one(
            base: DatRecord, name: str, cls: str, gems: list[Row], metadata: str
        ) -> list[Record]:
            if gems and cls not in GEM_CLASSES:
                msg = f"Unsupported SkillGems item class {cls!r}"
                raise ValueError(msg)
            variants = source_variants(gems)
            # Scope source evidence to this base. Different variants can have
            # the same granted effect or use different subsets of its stats.
            section_sources.clear()
            pages = command.build(source, args, [base])
            rendered: list[str] = []
            cacheable = True
            if not pages:
                msg = "No generated infobox"
                raise ValueError(msg)
            seen: set[str | None] = set()
            new_records: list[Record] = []
            for page in pages:
                record, rendered_text = check_gem_page(
                    gem_source, base, variants, page, section_sources
                )
                variant_id = record["variant"]
                if variant_id is not None:
                    seen.add(variant_id)
                if record["findings"] or record.get("internal_reason"):
                    cacheable = False
                rendered.append(rendered_text)
                identity_key = (metadata, variant_id)
                if identity_key in text_by_variant:
                    msg = f"Duplicate export {identity_key}"
                    raise ValueError(msg)
                text_by_variant[identity_key] = rendered_text
                new_records.append(record)
            if missing := variants.keys() - seen:
                msg = f"Missing variants: {sorted(missing)}"
                raise ValueError(msg)
            if on_export is not None:
                # Only a selectable variant can shadow another base name in the export cache.
                names = {name.casefold(), gem_name(name).casefold()}
                names.update(
                    gem_name(text).casefold()
                    for _, v in variants.values()
                    if (text := _row_text(v, "Name"))
                )
                on_export(metadata, name, names, "\n\n".join(rendered) if cacheable else None)
            return new_records

        try:
            records.extend(project_one(base, name, cls, gems, metadata))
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
    # A targeted recheck can legitimately contain only uncut gems. The caller
    # accounts for missing targets. A full audit must still cover skill gems.
    if metadata_ids is None and not any(item["game_class"] in GEM_CLASSES for item in records):
        msg = "No named skill gems in this build; cannot audit the export"
        raise ValueError(msg)
    counts: Counter[str] = Counter()
    for item in records:
        status = audit_status(item)
        item["status"] = status
        counts[status] += 1
    return GemBuild(
        records,
        text_by_variant,
        counts,
        skipped,
        diagnostics.total(),
        frozenset(metadata_ids) if metadata_ids is not None else None,
    )


def _finding_text(finding: Mapping[str, object]) -> str:
    message = finding.get("message")
    check = finding.get("check")
    reason = (
        message
        if isinstance(message, str) and message
        else finding_label(check if isinstance(check, str) else "")
    )
    if isinstance(owner := finding.get("owner"), str):
        reason += f" ({owner})"
    if (levels := finding.get("levels")) and _is_sequence(levels):
        reason += ": " + ", ".join(map(str, levels))
    return reason


def build_gem_drafts(
    command: BuilderCommand,
    source: WikiParser,
    args: BuilderOptions,
    *,
    on_review: Callable[[str], None],
    before_render: Callable[[], None] | None = None,
) -> tuple[DatRecord, list[Draft]]:
    """
    Select the same variants for CLI export and the reusable TUI reader.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    gem_source = _require_gem_source(source)
    base, match_base = select_gem(gem_source.rr, args.gem, args.effect)
    variants = source_variants(
        _dat_rows(gem_source.rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid))
    )
    # Select from the source, not the output being checked. An omitted or
    # mislabelled sibling must not turn a partial result into a cache hit.
    expected: set[str | None] = {
        key
        for key, (_, variant) in variants.items()
        if (not args.effect or game_id(variant["GrantedEffect"]) == args.effect)
        and (
            match_base
            or gem_name_matches(args.gem.casefold(), gem_name(_row_text(variant, "Name")), base)
        )
    }
    if not variants:
        expected.add(None)  # Uncut gems have no effect.
    if before_render is not None:
        before_render()
    evidence: dict[str, SectionEvidence] = {}
    args = replace(args, section_sources=evidence)
    pages = command.build(source, args, [base])
    selected: list[Draft] = []
    seen: set[str | None] = set()
    for page in pages:
        if page.topic != "gems" or page.fields is None:
            msg = "Gem builder did not produce Item arguments"
            raise ValueError(msg)
        data = page.fields
        raw_key = data.get("gem_effect_id")
        if isinstance(raw_key, str) and raw_key in variants and raw_key not in expected:
            continue
        record, _ = check_gem_page(gem_source, base, variants, page, evidence)
        key = record["variant"]
        if key in seen or key not in expected:
            msg = f"Unexpected or duplicate gem variant {key!r}"
            raise ValueError(msg)
        seen.add(key)
        label = f"{record['name']} ({key or record['id']})"
        reasons: list[str] = []
        internal = record.get("internal_reason")
        if isinstance(internal, str) and internal:
            reasons.append(internal)
        for finding in record["findings"]:
            if finding["severity"] == "error":
                msg = f"{label}: {_finding_text(finding)}"
                raise ValueError(msg)
            reasons.append(_finding_text(finding))
        if reasons:
            updated_page = replace(page, hold="; ".join(reasons))
            on_review(f"{label} · {updated_page.hold}")
        else:
            updated_page = page
        selected.append(updated_page)
    if not selected:
        msg = f"No exportable gem infobox for {args.gem!r}"
        raise ValueError(msg)
    if missing := expected - seen:
        msg = f"Missing gem variants: {sorted(map(str, missing))}"
        raise ValueError(msg)
    return base, selected
