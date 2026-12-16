"""Turn the existing release builders into a title and identity inventory."""

import json
import sys
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

from PyPoE.export.context import DataContext
from PyPoE.export.draft import Draft, ItemKey
from PyPoE.export.jobs import BatchJob, release_jobs
from PyPoE.support import diagnostics
from PyPoE.wiki.poe2.catalog import Catalog
from PyPoE.wiki.poe2.gems.checks import finding_label
from PyPoE.wiki.poe2.gems.projection import GemBuild, project_gems


@dataclass(slots=True)
class Inventory:
    pages: dict[str, list[Draft]] = field(default_factory=lambda: defaultdict(list))
    failures: list[tuple[str, str, str]] = field(default_factory=list)
    sources: dict[str, dict] = field(default_factory=dict)
    catalog: Catalog | None = None
    skipped: list[tuple[str, str, str]] = field(default_factory=list)

    def add_gems(self, build: GemBuild) -> None:
        failed = {record["id"] for record in build.records if record.get("status") == "error"}
        for row in build.records:
            if row["status"] == "internal":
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
            self.pages["gems"].append(
                Draft(
                    "gems",
                    row["name"],
                    build.text[row["id"], row["variant"]],
                    key,
                    hold=reasons or ("" if row["status"] == "checked" else "Check gem data"),
                )
            )


def _build_job(
    job: BatchJob, context: DataContext, topic: str, inventory: Inventory
) -> Iterator[Draft]:
    source, args = job.open(context, english_file_link=False, exclude_gems=True)
    if topic == "uniques":
        inventory.sources[topic] = {
            "url": source.source,
            "fetched_at": source.fetched_at,
            "reference_only": True,
        }

    def window(start: int, end: int | None) -> Iterator[Draft]:
        try:
            pages = job.command.build(source, replace(args, start=start, end=end))
        except Exception as exc:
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
            if (
                page.game != context.game
                or page.topic != topic
                or not page.title
                or not page.text.strip()
            ):
                inventory.failures.append(
                    (topic, page.out_file or job.name, "Invalid or empty draft")
                )
            elif page.topic == "items" and not page.key:
                inventory.failures.append((topic, page.title, "Missing item identity"))
            else:
                yield replace(page, text=page.text.strip(), fields=None)

    for start, end in job.windows(source):
        yield from window(start, end)
    if topic == "mods" and (source.inactive_ranges or source.placeholder_names):
        inventory.sources[topic] = {
            "inactive_ranges": source.inactive_ranges,
            "placeholder_names": source.placeholder_names,
        }


def build_inventory(
    context: DataContext, topics: set[str], output: Path, digest: str, debug: bool = False
) -> Inventory:
    inventory = Inventory()
    with diagnostics.quiet_mode(diagnostics.quiet or not debug) as quiet:
        if "data" in topics:
            from PyPoE.cli.catalog_builder import build_catalog

            if not quiet:
                print("Indexing client tables…", file=sys.stderr, flush=True)
            catalog, tables = build_catalog(context, output)
            inventory.catalog = catalog
            inventory.sources["data"] = {
                "tables": len(catalog.tables),
                "rows": sum(t.count for t in catalog.tables.values()),
                "shards": len(catalog.shards),
                "unreadable": len(catalog.failures),
                "report": "tables.json",
            }
            for name in sorted(catalog.failures):
                inventory.failures.append(("data", name, tables[name]["reason"]))
            for name, issues in catalog.unindexed.items():
                count = sum(map(len, issues.values()))
                reason = (
                    f"Missing or ambiguous {catalog.tables[name].key} in {count} rows. "
                    "Use the zero-based row numbers under unindexed in tables.json."
                )
                inventory.skipped.append(("data", name, reason))
        if "gems" in topics:
            if not quiet:
                print("Building gems and checking client values…", file=sys.stderr, flush=True)
            gems = project_gems(
                context, debug=debug, progress=diagnostics.console if sys.stderr.isatty() else None
            )
            audit = gems.report(
                getattr(context.patch, "value", str(context.patch)), context.language, digest
            )
            (output / "gems.json").write_text(
                json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            inventory.add_gems(gems)
            del gems, audit
        for job in release_jobs(topics):
            topic = job.topic
            if not quiet:
                print(f"Building {job.name}…", file=sys.stderr, flush=True)
            try:
                inventory.pages[topic].extend(_build_job(job, context, topic, inventory))
            except Exception as exc:
                if debug:
                    raise
                inventory.failures.append((topic, job.name, f"{type(exc).__name__}: {exc}"))
    return inventory
