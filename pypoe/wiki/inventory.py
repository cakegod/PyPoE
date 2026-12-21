"""Turn the existing release builders into a title and identity inventory."""

import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Literal, TypedDict, Unpack, cast
lazy from pathlib import Path

from pypoe.export.draft import Draft, ItemKey
from pypoe.export.jobs import BatchJob, release_jobs
from pypoe.game.storage.common import ParserError
from pypoe.support import diagnostics
from pypoe.support.options import validate_options
from pypoe.wiki.poe2.gem_projection import GemBuild, project_gems
from pypoe.wiki.poe2.gems.checks import finding_label
lazy from pypoe.export.catalog import BuilderParser
lazy from pypoe.export.context import DataContext
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.export.result import ExporterResult
lazy from pypoe.game.formats.dat import DatRecord
lazy from pypoe.wiki.poe2.catalog import Catalog

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_POE2 = 2
_WINDOW_FAILURES = (OSError, ValueError, TypeError, KeyError, RuntimeError, IndexError, ParserError)


def _stderr(line: str) -> None:
    payload = line + "\n"
    written = sys.stderr.write(payload)
    if written is not None and written != len(payload):
        raise OSError("Short write to terminal")
    flushed = sys.stderr.flush()
    if flushed is not None:
        raise OSError("Unexpected stderr flush result")


@dataclass(slots=True)
class Inventory:
    pages: dict[str, list[Draft]] = field(default_factory=lambda: defaultdict(list))
    failures: list[tuple[str, str, str]] = field(default_factory=list)
    sources: dict[str, dict[str, object]] = field(default_factory=dict)
    catalog: Catalog | None = None
    skipped: list[tuple[str, str, str]] = field(default_factory=list)
    audit: dict[str, object] = field(default_factory=dict)

    def add_gems(self, build: GemBuild, selected: set[str] | None = None) -> None:
        failed = {record["id"] for record in build.records if record.get("status") == "error"}
        for row in build.records:
            if row.get("status") == "internal":
                continue
            key = ItemKey(row["id"], row["effect"] or "", row["variant"] or "")
            reasons = ", ".join(
                str(entry.get("message") or finding_label(str(entry["check"])))
                for entry in row["findings"]
            )
            if row["id"] in failed:
                self.failures.append(
                    ("gems", row["name"], reasons or f"Another variant failed for {key.metadata}")
                )
                continue
            page = Draft(
                "gems",
                row["name"],
                build.text[row["id"], row["variant"]],
                key,
                hold=reasons or ("" if row.get("status") == "checked" else "Check gem data"),
            )
            if selected is None or page.identity[1] in selected:
                self.pages["gems"].append(page)


class _InventoryOptions(TypedDict, total=False):
    debug: bool
    targets: dict[str, set[str]] | None
    series_id: str | None
    modules: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _InventoryRun:
    context: DataContext
    topics: set[str]
    output: Path
    digest: str
    debug: bool = False
    targets: dict[str, set[str]] | None = None
    series_id: str | None = None
    modules: tuple[str, ...] = ()
    quiet: bool = True


@dataclass(frozen=True, slots=True)
class _JobRequest:
    job: BatchJob
    context: DataContext
    topics: set[str]
    inventory: Inventory
    targets: dict[str, set[str]] | None
    series_id: str | None


def _job_scope(
    job: BatchJob, topics: set[str], game: int
) -> tuple[set[str], str, Literal["items", "gems"] | None]:
    shared_items = game == 1 and job.topic == "items"
    outputs = topics & {"items", "gems"} if shared_items else {job.topic}
    topic = "gems" if outputs == {"gems"} else job.topic
    scope: Literal["items", "gems"] | None = None
    if job.topic == "items" and len(outputs) == 1:
        if topic == "items":
            scope = "items"
        elif topic == "gems":
            scope = "gems"
    return outputs, topic, scope


def _open_job(
    job: BatchJob,
    context: DataContext,
    scope: Literal["items", "gems"] | None,
    topic: str,
    series_id: str | None,
) -> tuple[BuilderParser, BuilderOptions]:
    source, args = job.open(context, english_file_link=False, item_scope=scope)
    if topic in {"maps", "atlas-nodes"}:
        args = replace(args, map_series_id=series_id)
    return source, args


def _page_error(page: Draft, game: int, outputs: set[str]) -> str | None:
    if page.game != game or page.topic not in outputs or not page.title or not page.text.strip():
        return "Invalid or empty draft"
    if page.topic in {"items", "gems"} and not page.key:
        return "Missing item identity"
    return None


class _JobBuilder:
    job: BatchJob
    context: DataContext
    topics: set[str]
    inventory: Inventory
    targets: dict[str, set[str]] | None
    series_id: str | None
    source: BuilderParser
    args: BuilderOptions
    topic: str
    outputs: set[str]
    selected: list[DatRecord] | None = None
    export: Callable[..., ExporterResult] | None = None

    def __init__(self, request: _JobRequest) -> None:
        self.job = request.job
        self.context = request.context
        self.topics = request.topics
        self.inventory = request.inventory
        self.targets = request.targets
        self.series_id = request.series_id
        outputs, topic, scope = _job_scope(self.job, self.topics, self.context.game)
        self.outputs, self.topic = outputs, topic
        self.source, self.args = _open_job(
            self.job, self.context, scope, self.topic, self.series_id
        )

    def run(self) -> Iterator[Draft]:
        self._record_source()
        self.args = self._apply_targets(self.args)
        if self.selected is not None:
            candidate = getattr(self.source, "export", None)
            self.export = (
                cast("Callable[..., ExporterResult]", candidate) if callable(candidate) else None
            )
        yield from self._emit()
        self._record_mod_metadata()

    def _record_source(self) -> None:
        if self.topic == "uniques":
            self.inventory.sources[self.topic] = {
                "url": getattr(self.source, "source", ""),
                "fetched_at": getattr(self.source, "fetched_at", ""),
                "reference_only": True,
            }

    def _apply_targets(self, args: BuilderOptions) -> BuilderOptions:
        targets = self.targets
        if targets is None:
            return args
        ids = {key for name in self.outputs for key in targets.get(name, ())}
        if self.job.topic == "items":
            ids = {ItemKey.target_metadata(key) for key in ids}
        if self.job.table:
            table = self.source.rr[self.job.table]
            table.ensure_index("Id")
            self.selected = sorted(
                (row for key in ids for row in table.index["Id"].get(key, ())),
                key=lambda row: row.rowid,
            )
        return replace(args, id=tuple(sorted(ids)))

    def _emit(self) -> Iterator[Draft]:
        selected = self.selected
        if selected is not None:
            size = self.job.chunk or len(selected) or 1
            for i in range(0, len(selected), size):
                yield from self._window(i, min(i + size, len(selected)))
        else:
            for start, end in self.job.windows(self.source):
                yield from self._window(start, end)

    def _window_label(self, start: int, end: int | None) -> str:
        return self.job.name if end is None else f"{self.job.name} rows {start}..{end - 1}"

    def _window(self, start: int, end: int | None) -> Iterator[Draft]:
        if self.selected is not None and not callable(self.export):
            message = f"{self.job.name} source cannot export selected rows"
            self.inventory.failures.append(
                (self.topic, self._window_label(start, end), f"TypeError: {message}")
            )
            return
        try:
            pages = self._render(start, end)
        except _WINDOW_FAILURES as exc:
            yield from self._window_error(start, end, exc)
            return
        yield from self._accept_pages(pages)

    def _render(self, start: int, end: int | None) -> ExporterResult:
        if self.selected is None:
            return self.job.command.build(self.source, replace(self.args, start=start, end=end))
        from pypoe.export.context import use_data_context

        with use_data_context(self.context):
            export_fn = cast("Callable[..., ExporterResult]", self.export)
            return export_fn(self.args, self.selected[start:end])

    def _window_error(self, start: int, end: int | None, exc: Exception) -> Iterator[Draft]:
        if isinstance(exc, ValueError) and end is not None and end - start > 1:
            middle = (start + end) // 2
            yield from self._window(start, middle)
            yield from self._window(middle, end)
            return
        self.inventory.failures.append(
            (self.topic, self._window_label(start, end), f"{type(exc).__name__}: {exc}")
        )

    def _accept_pages(self, pages: ExporterResult) -> Iterator[Draft]:
        self.inventory.skipped.extend(
            (self.topic, title, reason) for title, reason in pages.skipped
        )
        self.inventory.failures.extend(
            (self.topic, title, reason) for title, reason in pages.failures
        )
        for page in pages:
            if self.targets is not None and page.identity[1] not in self.targets.get(
                page.topic, ()
            ):
                continue
            error = _page_error(page, self.context.game, self.outputs)
            if error is not None:
                self.inventory.failures.append((self.topic, page.out_file or self.job.name, error))
            else:
                yield replace(page, text=page.text.strip(), fields=None)

    def _record_mod_metadata(self) -> None:
        inactive_ranges = getattr(self.source, "inactive_ranges", None)
        placeholder_names = getattr(self.source, "placeholder_names", None)
        if (
            self.context.game == _POE2
            and self.topic == "mods"
            and (inactive_ranges or placeholder_names)
        ):
            self.inventory.sources[self.topic] = {
                "inactive_ranges": inactive_ranges,
                "placeholder_names": placeholder_names,
            }


def _build_job(request: _JobRequest) -> Iterator[Draft]:
    return _JobBuilder(request).run()


class _AuditSource:
    rr: object
    it: object

    def __init__(self, data: DataContext) -> None:
        self.rr = data.rr
        self.it = data.it


def _collect_catalog(run: _InventoryRun, inventory: Inventory) -> None:
    if run.context.game != _POE2 or "data" not in run.topics:
        return
    from pypoe.wiki.poe2.catalog_builder import FailedTable, build_catalog

    if not run.quiet:
        _stderr("Indexing client tables…")
    catalog, tables = build_catalog(run.context, run.output)
    inventory.catalog = catalog
    available = catalog.tables
    inventory.sources["data"] = {
        "tables": len(available),
        "rows": sum(t.count for t in available.values()),
        "shards": len(catalog.shards),
        "unreadable": len(catalog.failures),
        "report": "tables.json",
    }
    for name in sorted(catalog.failures):
        record = tables[name]
        reason = record.reason if isinstance(record, FailedTable) else ""
        inventory.failures.append(("data", name, reason))
    for name, issues in catalog.unindexed.items():
        count = sum(map(len, issues.values()))
        reason = (
            f"Missing or ambiguous {available[name].key} in {count} rows. "
            "Use the zero-based row numbers under unindexed in tables.json."
        )
        inventory.skipped.append(("data", name, reason))


def _collect_gems(run: _InventoryRun, inventory: Inventory) -> None:
    selected = run.targets.get("gems", set()) if run.targets is not None else None
    if (
        run.context.game != _POE2
        or "gems" not in run.topics
        or (selected is not None and not selected)
    ):
        return
    if not run.quiet:
        _stderr("Building gems and checking client values…")
    gems = project_gems(
        run.context,
        debug=run.debug,
        progress=diagnostics.console if sys.stderr.isatty() else None,
        metadata_ids={ItemKey.target_metadata(key) for key in selected}
        if selected is not None
        else None,
    )
    audit = gems.report(
        getattr(run.context.patch, "value", str(run.context.patch)),
        run.context.language,
        run.digest,
    )
    audit_text = json.dumps(audit, ensure_ascii=False, indent=2) + "\n"
    if (run.output / "gems.json").write_text(audit_text, encoding="utf-8") != len(audit_text):
        raise OSError("Short write for gems.json")
    inventory.add_gems(gems, selected)


def _collect_jobs(run: _InventoryRun, inventory: Inventory) -> None:
    for job in release_jobs(run.topics, run.modules, game=run.context.game):
        if not run.quiet:
            _stderr(f"Building {job.name}…")
        try:
            request = _JobRequest(
                job, run.context, run.topics, inventory, run.targets, run.series_id
            )
            for page in _build_job(request):
                inventory.pages[page.topic].append(page)
        except Exception as exc:
            if run.debug:
                raise
            inventory.failures.append((job.topic, job.name, f"{type(exc).__name__}: {exc}"))


def _collect_audit(run: _InventoryRun, inventory: Inventory) -> None:
    if run.context.game != _POE2 or "items" not in run.topics or run.targets is not None:
        return
    from pypoe.wiki.poe2.item_audit import audit_base_items

    inventory.audit = audit_base_items(
        _AuditSource(run.context), inventory.pages.get("items", ()), inventory.skipped
    ).as_dict()


def _check_unmatched_targets(run: _InventoryRun, inventory: Inventory) -> None:
    if run.targets is None:
        return
    for topic in sorted(run.topics & {"items", "gems"}):
        wanted = run.targets.get(topic, set())
        found = {page.identity[1] for page in inventory.pages.get(topic, ())}
        for identity in sorted(wanted - found):
            inventory.failures.append(
                (topic, identity, "No exportable draft for reviewed identity")
            )


def _inventory_run(
    context: DataContext,
    topics: set[str],
    output: Path,
    digest: str,
    options: _InventoryOptions,
) -> _InventoryRun:
    return _InventoryRun(
        context,
        topics,
        output,
        digest,
        debug=options.get("debug", False),
        targets=options.get("targets"),
        series_id=options.get("series_id"),
        modules=options.get("modules", ()),
    )


def build_inventory(
    context: DataContext,
    topics: set[str],
    output: Path,
    digest: str,
    **options: Unpack[_InventoryOptions],
) -> Inventory:
    validate_options("build_inventory", options, _InventoryOptions)
    inventory = Inventory()
    run = _inventory_run(context, topics, output, digest, options)
    with diagnostics.quiet_mode(diagnostics.quiet or not run.debug) as quiet:
        active = replace(run, quiet=quiet)
        _collect_catalog(active, inventory)
        _collect_gems(active, inventory)
        _collect_jobs(active, inventory)
    _collect_audit(run, inventory)
    _check_unmatched_targets(run, inventory)
    return inventory
