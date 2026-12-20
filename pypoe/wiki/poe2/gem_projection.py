"""One pass over the client to build checked gem records and rendered variants."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Protocol, TypeGuard, cast, final

from pypoe import __version__
from pypoe.export.catalog import BuilderCommand, BuilderParser
from pypoe.export.options import BuilderOptions
from pypoe.game.constants.poe2 import GemStyles
from pypoe.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader
from pypoe.game.storage.common import ParserError
from pypoe.wiki.game_id import game_id
from pypoe.wiki.item_fields import gem_effects
from pypoe.wiki.poe2.article import comparison_fields
from pypoe.wiki.poe2.gems.checks import (
    finding_label,
    internal_reason,
    missing_fields,
    variant_findings,
)
from pypoe.wiki.poe2.gems.comparison import (
    AUDIT_VERSION,
    Record,
    audit_status,
    decoded_fields,
)
from pypoe.wiki.poe2.gems.infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    CompactGem,
    gem_name,
)
from pypoe.wiki.poe2.gems.source import gem_name_matches, select_gem
lazy from pypoe.export.context import DataContext
lazy from pypoe.export.draft import Draft
lazy from pypoe.wiki.parser_base import WikiParser
lazy from pypoe.wiki.poe2.skill_stats import Row
lazy from pypoe.wiki.poe2.skills import SectionEvidence

_PROJECTION_FAILURES = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    RuntimeError,
    ParserError,
)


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
    raise TypeError("Gem builder did not return a compatible source")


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
    for gem, variant in gem_effects(cast("Iterable[DatRecord]", gems), GemStyles.DEFAULT):
        key = game_id(variant)
        if key in variants:
            raise ValueError(f"Ambiguous source variant {key}")
        variants[key] = (gem, variant)
    return variants


@dataclass(frozen=True, slots=True)
class _PageHead:
    metadata: str
    cls: str
    name: str
    packed: Mapping[str, object]
    rendered_text: str
    arguments: dict[str, str]
    parsed: CompactGem
    effect: str | None


def _read_page_head(base: DatRecord, page: Draft) -> _PageHead:
    raw_name = base["Name"]
    metadata = game_id(base)
    cls = game_id(base["ItemClass"])
    name = raw_name if isinstance(raw_name, str) else ""
    if page.topic != "gems" or page.fields is None:
        raise ValueError("Expected an Item infobox")
    text = page.text
    rendered_text = text.rstrip()
    arguments = comparison_fields(text, generated=True)
    parsed = CompactGem.parse(arguments)
    if not arguments.get("name"):
        raise ValueError(f"Missing gem name for {metadata}")
    return _PageHead(
        metadata=metadata,
        cls=cls,
        name=name,
        packed=page.fields,
        rendered_text=rendered_text,
        arguments=arguments,
        parsed=parsed,
        effect=parsed.key.skill or None,
    )


def _page_findings(page: Draft, head: _PageHead) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    if page.hold:
        findings.append({"severity": "review", "check": "draft_hold", "message": page.hold})
    if changed := missing_fields(head.packed, head.arguments):
        findings.append({"severity": "error", "check": "wikitext_round_trip", "fields": changed})
    if head.parsed.key.metadata != head.metadata or head.arguments.get("class_id") != head.cls:
        findings.append(
            {"severity": "error", "check": "wrong_identity", "actual": head.parsed.key.metadata}
        )
    return findings


def _variant_details(
    source: _GemSource,
    head: _PageHead,
    variants: Mapping[str, tuple[Row, Row]],
    section_sources: Mapping[str, SectionEvidence],
) -> tuple[str | None, str | None, list[dict[str, object]]]:
    if head.cls not in GEM_CLASSES:
        return None, None, []
    variant_id = head.parsed.key.variant
    if not variant_id or variant_id not in variants:
        raise ValueError(f"Unknown gem variant {variant_id!r} for {head.metadata}")
    gem, variant = variants[variant_id]
    display = _row_text(variant, "Name") or head.name
    if head.effect != game_id(variant["GrantedEffect"]) or head.arguments["name"] != gem_name(
        display
    ):
        raise ValueError(f"Wrong granted effect or name for {variant_id}")
    internal = internal_reason(variant)
    checks = variant_findings(
        source, head.parsed.decoded, gem, variant, section_sources.get(variant_id)
    )
    return variant_id, internal, checks


def _gem_record(
    head: _PageHead,
    variant_id: str | None,
    internal: str | None,
    findings: list[dict[str, object]],
    section_sources: Mapping[str, SectionEvidence],
) -> Record:
    record: Record = {
        "name": head.arguments["name"],
        "id": head.metadata,
        "effect": head.effect,
        "variant": variant_id,
        "fields": decoded_fields(head.parsed.decoded),
        "game_class": head.cls,
        "findings": findings,
    }
    if variant_id and (evidence := section_sources.get(variant_id)) and evidence.untranslated:
        record["untranslated_stats"] = sorted(evidence.untranslated)
    if internal:
        record["internal_reason"] = internal
    return record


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
    """
    head = _read_page_head(base, page)
    findings = _page_findings(page, head)
    variant_id, internal, checks = _variant_details(source, head, variants, section_sources)
    findings.extend(checks)
    record = _gem_record(head, variant_id, internal, findings, section_sources)
    return record, head.rendered_text


@final
class _GemProjector:
    """Project all selectable bases while preserving per-base failure records."""

    def __init__(
        self,
        context: DataContext,
        *,
        debug: bool = False,
        progress: Callable[[str], None] | None = None,
        on_export: Callable[[str, str, set[str], str | None], None] | None = None,
        metadata_ids: set[str] | None = None,
    ) -> None:
        from pypoe.wiki.poe2.items import ItemsParser

        self.progress = progress
        self.on_export = on_export
        self.metadata_ids = metadata_ids
        self.diagnostics: Counter[str] = Counter()
        self.section_sources: dict[str, SectionEvidence] = {}
        self.text_by_variant: dict[tuple[str, str | None], str] = {}
        self.records: list[Record] = []
        self.next_progress = 250
        self.skipped = 0
        self.args = BuilderOptions(
            debug=debug,
            skill_diagnostics=self.diagnostics,
            section_sources=self.section_sources,
            patch=context.patch,
            item_scope="gems",
            store_images=False,
            english_file_link=False,
            format="template",
        )
        self.command = BuilderCommand(ItemsParser, ItemsParser.export)
        self.source: BuilderParser = self.command.open(".", self.args, context)
        self.gem_source = _require_gem_source(self.source)

    def run(self) -> GemBuild:
        gem_index = self.gem_source.rr["SkillGems.dat64"].index["BaseItemType"]
        for base in self.gem_source.rr["BaseItemTypes.dat64"]:
            self._project_base(base, gem_index)
        # A targeted recheck can legitimately contain only uncut gems. The caller
        # accounts for missing targets. A full audit must still cover skill gems.
        if self.metadata_ids is None and not any(
            item["game_class"] in GEM_CLASSES for item in self.records
        ):
            raise ValueError("No named skill gems in this build; cannot audit the export")
        counts = self._count_statuses()
        return GemBuild(
            self.records,
            self.text_by_variant,
            counts,
            self.skipped,
            self.diagnostics.total(),
            frozenset(self.metadata_ids) if self.metadata_ids is not None else None,
        )

    def _project_base(self, base: DatRecord, gem_index: IndexMap) -> None:
        if self.metadata_ids is not None and game_id(base) not in self.metadata_ids:
            return
        raw_name = base["Name"]
        cls = game_id(base["ItemClass"])
        name = raw_name if isinstance(raw_name, str) else ""
        gems = _dat_rows(gem_index.get(base.rowid))
        if cls not in GEM_ITEM_CLASSES and not gems:
            return
        if not name or "[DNT" in name or "[UNUSED" in name:
            self.skipped += 1
            return
        if len(self.records) >= self.next_progress and self.progress is not None:
            self.progress(f"  {len(self.records):,} records processed")
            self.next_progress += 250
        metadata = game_id(base)
        try:
            self.records.extend(self._project_one(base, name, cls, gems))
        except _PROJECTION_FAILURES as exc:
            self.records.append(_failed_record(name, metadata, cls, exc))

    def _project_one(self, base: DatRecord, name: str, cls: str, gems: list[Row]) -> list[Record]:
        if gems and cls not in GEM_CLASSES:
            raise ValueError(f"Unsupported SkillGems item class {cls!r}")
        variants = source_variants(gems)
        # Scope source evidence to this base. Different variants can have
        # the same granted effect or use different subsets of its stats.
        self.section_sources.clear()
        metadata = game_id(base)
        records, rendered, seen, cacheable = self._render_pages(base, metadata, variants)
        if missing := variants.keys() - seen:
            raise ValueError(f"Missing variants: {sorted(missing)}")
        self._notify_export(metadata, name, variants, rendered, cacheable=cacheable)
        return records

    def _render_pages(
        self, base: DatRecord, metadata: str, variants: Mapping[str, tuple[Row, Row]]
    ) -> tuple[list[Record], list[str], set[str | None], bool]:
        pages = self.command.build(self.source, self.args, [base])
        if not pages:
            raise ValueError("No generated infobox")
        rendered: list[str] = []
        seen: set[str | None] = set()
        cacheable = True
        new_records: list[Record] = []
        for page in pages:
            record, rendered_text = check_gem_page(
                self.gem_source, base, variants, page, self.section_sources
            )
            variant_id = record["variant"]
            if variant_id is not None:
                seen.add(variant_id)
            if record["findings"] or record.get("internal_reason"):
                cacheable = False
            rendered.append(rendered_text)
            identity_key = (metadata, variant_id)
            if identity_key in self.text_by_variant:
                raise ValueError(f"Duplicate export {identity_key}")
            self.text_by_variant[identity_key] = rendered_text
            new_records.append(record)
        return new_records, rendered, seen, cacheable

    def _notify_export(
        self,
        metadata: str,
        name: str,
        variants: Mapping[str, tuple[Row, Row]],
        rendered: list[str],
        *,
        cacheable: bool,
    ) -> None:
        if self.on_export is None:
            return
        # Only a selectable variant can shadow another base name in the export cache.
        names = {name.casefold(), gem_name(name).casefold()}
        names.update(
            gem_name(text).casefold()
            for _, variant in variants.values()
            if (text := _row_text(variant, "Name"))
        )
        self.on_export(metadata, name, names, "\n\n".join(rendered) if cacheable else None)

    def _count_statuses(self) -> Counter[str]:
        counts: Counter[str] = Counter()
        for item in self.records:
            status = audit_status(item)
            item["status"] = status
            counts[status] += 1
        return counts


def _failed_record(name: str, metadata: str, cls: str, exc: Exception) -> Record:
    return {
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
    """
    return _GemProjector(
        context, debug=debug, progress=progress, on_export=on_export, metadata_ids=metadata_ids
    ).run()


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


def _expected_variants(
    variants: Mapping[str, tuple[Row, Row]],
    args: BuilderOptions,
    base: DatRecord,
    *,
    match_base: bool,
) -> set[str | None]:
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
    return expected


@final
class _DraftCollector:
    """Validate selected gem drafts and attach review holds in source order."""

    def __init__(
        self,
        gem_source: _GemSource,
        base: DatRecord,
        variants: Mapping[str, tuple[Row, Row]],
        expected: set[str | None],
        on_review: Callable[[str], None],
    ) -> None:
        self.gem_source = gem_source
        self.base = base
        self.variants = variants
        self.expected = expected
        self.on_review = on_review
        self.selected: list[Draft] = []
        self.seen: set[str | None] = set()

    def collect(
        self,
        pages: Iterable[Draft],
        evidence: dict[str, SectionEvidence],
        query: str,
    ) -> list[Draft]:
        for page in pages:
            self._collect_page(page, evidence)
        if not self.selected:
            raise ValueError(f"No exportable gem infobox for {query!r}")
        if missing := self.expected - self.seen:
            raise ValueError(f"Missing gem variants: {sorted(map(str, missing))}")
        return self.selected

    def _collect_page(self, page: Draft, evidence: dict[str, SectionEvidence]) -> None:
        if page.topic != "gems" or page.fields is None:
            raise ValueError("Gem builder did not produce Item arguments")
        raw_key = page.fields.get("gem_effect_id")
        if isinstance(raw_key, str) and raw_key in self.variants and raw_key not in self.expected:
            return
        record, _ = check_gem_page(self.gem_source, self.base, self.variants, page, evidence)
        key = record["variant"]
        if key in self.seen or key not in self.expected:
            raise ValueError(f"Unexpected or duplicate gem variant {key!r}")
        self.seen.add(key)
        self.selected.append(self._reviewed_page(page, record))

    def _reviewed_page(self, page: Draft, record: Record) -> Draft:
        key = record["variant"]
        label = f"{record['name']} ({key or record['id']})"
        reasons: list[str] = []
        internal = record.get("internal_reason")
        if isinstance(internal, str) and internal:
            reasons.append(internal)
        for finding in record["findings"]:
            if finding["severity"] == "error":
                raise ValueError(f"{label}: {_finding_text(finding)}")
            reasons.append(_finding_text(finding))
        if not reasons:
            return page
        updated_page = replace(page, hold="; ".join(reasons))
        self.on_review(f"{label} · {updated_page.hold}")
        return updated_page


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
    """
    gem_source = _require_gem_source(source)
    base, match_base = select_gem(gem_source.rr, args.gem, args.effect)
    variants = source_variants(
        _dat_rows(gem_source.rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid))
    )
    # Select from the source, not the output being checked. An omitted or
    # mislabelled sibling must not turn a partial result into a cache hit.
    expected = _expected_variants(variants, args, base, match_base=match_base)
    if before_render is not None:
        before_render()
    evidence: dict[str, SectionEvidence] = {}
    args = replace(args, section_sources=evidence)
    pages = command.build(source, args, [base])
    collector = _DraftCollector(gem_source, base, variants, expected, on_review)
    selected = collector.collect(pages, evidence, args.gem)
    return base, selected
