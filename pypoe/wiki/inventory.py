"""Turn the existing release builders into a title and identity inventory."""

import json
import sys
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from pypoe.export.context import DataContext
from pypoe.export.draft import Draft, ItemKey
from pypoe.export.jobs import BatchJob, release_jobs
from pypoe.game.storage.common import ParserError
from pypoe.support import diagnostics
from pypoe.wiki.poe2.catalog import Catalog
from pypoe.wiki.poe2.gem_projection import GemBuild, project_gems
from pypoe.wiki.poe2.gems.checks import finding_label

if TYPE_CHECKING:
    from pypoe.export.result import ExporterResult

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


def _build_job(
    job: BatchJob,
    context: DataContext,
    topics: set[str],
    inventory: Inventory,
    targets: dict[str, set[str]] | None,
    series_id: str | None,
) -> Iterator[Draft]:
    shared_items = context.game == 1 and job.topic == "items"
    outputs = topics & {"items", "gems"} if shared_items else {job.topic}
    topic = "gems" if outputs == {"gems"} else job.topic
    scope: Literal["items", "gems"] | None = None
    if job.topic == "items" and len(outputs) == 1:
        if topic == "items":
            scope = "items"
        elif topic == "gems":
            scope = "gems"
    source, args = job.open(context, english_file_link=False, item_scope=scope)
    if topic in {"maps", "atlas-nodes"}:
        args = replace(args, map_series_id=series_id)
    if topic == "uniques":
        inventory.sources[topic] = {
            "url": getattr(source, "source", ""),
            "fetched_at": getattr(source, "fetched_at", ""),
            "reference_only": True,
        }

    selected = None
    if targets is not None:
        ids = {key for name in outputs for key in targets.get(name, ())}
        if job.topic == "items":
            ids = {ItemKey.target_metadata(key) for key in ids}
        args = replace(args, id=tuple(sorted(ids)))
        if job.table:
            # Keep every matching row, including duplicate IDs and all variants of a gem.
            table = source.rr[job.table]
            table.ensure_index("Id")
            selected = sorted(
                (row for key in ids for row in table.index["Id"].get(key, ())),
                key=lambda row: row.rowid,
            )

    export = getattr(source, "export", None) if selected is not None else None

    def window(start: int, end: int | None) -> Iterator[Draft]:
        if selected is not None and not callable(export):
            label = job.name if end is None else f"{job.name} rows {start}..{end - 1}"
            msg = f"{job.name} source cannot export selected rows"
            inventory.failures.append((topic, label, f"TypeError: {msg}"))
            return
        try:
            if selected is None:
                pages = job.command.build(source, replace(args, start=start, end=end))
            else:
                from pypoe.export.context import use_data_context

                with use_data_context(context):
                    export_fn = cast("Callable[..., ExporterResult]", export)
                    pages = export_fn(args, selected[start:end])
        except _WINDOW_FAILURES as exc:
            # One malformed record should not hide every good page in its window.
            if isinstance(exc, ValueError) and end is not None and end - start > 1:
                middle = (start + end) // 2
                yield from window(start, middle)
                yield from window(middle, end)
                return
            label = job.name if end is None else f"{job.name} rows {start}..{end - 1}"
            inventory.failures.append((topic, label, f"{type(exc).__name__}: {exc}"))
            return
        inventory.skipped.extend((topic, title, reason) for title, reason in pages.skipped)
        inventory.failures.extend((topic, title, reason) for title, reason in pages.failures)
        for page in pages:
            if targets is not None and page.identity[1] not in targets.get(page.topic, ()):
                continue
            if (
                page.game != context.game
                or page.topic not in outputs
                or not page.title
                or not page.text.strip()
            ):
                inventory.failures.append(
                    (topic, page.out_file or job.name, "Invalid or empty draft")
                )
            elif page.topic in {"items", "gems"} and not page.key:
                inventory.failures.append((topic, page.title, "Missing item identity"))
            else:
                yield replace(page, text=page.text.strip(), fields=None)

    if selected is not None:
        size = job.chunk or len(selected) or 1
        for i in range(0, len(selected), size):
            yield from window(i, min(i + size, len(selected)))
    else:
        for start, end in job.windows(source):
            yield from window(start, end)
    inactive_ranges = getattr(source, "inactive_ranges", None)
    placeholder_names = getattr(source, "placeholder_names", None)
    if context.game == _POE2 and topic == "mods" and (inactive_ranges or placeholder_names):
        inventory.sources[topic] = {
            "inactive_ranges": inactive_ranges,
            "placeholder_names": placeholder_names,
        }


def build_inventory(
    context: DataContext,
    topics: set[str],
    output: Path,
    digest: str,
    *,
    debug: bool = False,
    targets: dict[str, set[str]] | None = None,
    series_id: str | None = None,
    modules: tuple[str, ...] = (),
) -> Inventory:
    inventory = Inventory()
    with diagnostics.quiet_mode(diagnostics.quiet or not debug) as quiet:
        if context.game == _POE2 and "data" in topics:
            from pypoe.wiki.poe2.catalog_builder import build_catalog

            if not quiet:
                _stderr("Indexing client tables…")
            catalog, tables = build_catalog(context, output)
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
                inventory.failures.append(("data", name, str(tables[name].get("reason", ""))))
            for name, issues in catalog.unindexed.items():
                count = sum(map(len, issues.values()))
                reason = (
                    f"Missing or ambiguous {available[name].key} in {count} rows. "
                    "Use the zero-based row numbers under unindexed in tables.json."
                )
                inventory.skipped.append(("data", name, reason))
        selected = targets.get("gems", set()) if targets is not None else None
        if context.game == _POE2 and "gems" in topics and (selected is None or selected):
            if not quiet:
                _stderr("Building gems and checking client values…")
            gems = project_gems(
                context,
                debug=debug,
                progress=diagnostics.console if sys.stderr.isatty() else None,
                metadata_ids={ItemKey.target_metadata(key) for key in selected}
                if selected is not None
                else None,
            )
            audit = gems.report(
                getattr(context.patch, "value", str(context.patch)), context.language, digest
            )
            audit_text = json.dumps(audit, ensure_ascii=False, indent=2) + "\n"
            if (output / "gems.json").write_text(audit_text, encoding="utf-8") != len(audit_text):
                raise OSError("Short write for gems.json")
            inventory.add_gems(gems, selected)
            del gems, audit
        for job in release_jobs(topics, modules, game=context.game):
            if not quiet:
                _stderr(f"Building {job.name}…")
            try:
                for page in _build_job(job, context, topics, inventory, targets, series_id):
                    inventory.pages[page.topic].append(page)
            except Exception as exc:
                if debug:
                    raise
                inventory.failures.append((job.topic, job.name, f"{type(exc).__name__}: {exc}"))
    if context.game == _POE2 and "items" in topics and targets is None:
        from pypoe.wiki.poe2.item_audit import audit_base_items

        class _AuditSource:
            rr: object
            it: object

            def __init__(self, data: DataContext) -> None:
                self.rr = data.rr
                self.it = data.it

        inventory.audit = audit_base_items(
            _AuditSource(context), inventory.pages.get("items", ()), inventory.skipped
        ).as_dict()
    if targets is not None:
        for topic in sorted(topics & {"items", "gems"}):
            wanted = targets.get(topic, set())
            found = {page.identity[1] for page in inventory.pages.get(topic, ())}
            for identity in sorted(wanted - found):
                inventory.failures.append(
                    (topic, identity, "No exportable draft for reviewed identity")
                )
    return inventory
