"""Turn the existing release builders into a title and identity inventory."""

import argparse
import json
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from PyPoE.cli import console as core
from PyPoE.cli.gem_audit import GemBuild, project_gems
from PyPoE.wiki.poe2.batch import release_memory
from PyPoE.wiki.poe2.builders import release_jobs
from PyPoE.wiki.poe2.catalog import Catalog
from PyPoE.wiki.poe2.page import PageResult
from PyPoE.wiki.poe2.parser import DataContext, WikiCondition
from PyPoE.wiki.poe2.release import ItemKey, Projection
from PyPoE.wiki.poe2.runner import BatchJob

_JOB_TOPICS = {
    "passive": "passives",
    "alternate passive": "passives",
    "area": "areas",
    "ascendancy": "ascendancies",
}


@dataclass(slots=True)
class Inventory:
    pages: dict[str, list[Projection]] = field(default_factory=lambda: defaultdict(list))
    failures: list[tuple[str, str, str]] = field(default_factory=list)
    sources: dict[str, dict] = field(default_factory=dict)
    catalog: Catalog | None = None

    def add_gems(self, build: GemBuild) -> None:
        failed = {record["id"] for record in build.records if record.get("status") == "error"}
        for row in build.records:
            key = ItemKey(row["id"], row["effect"] or "", row["variant"] or "")
            reasons = ", ".join(
                str(entry.get("message", entry["check"])) for entry in row["findings"]
            )
            if row["id"] in failed:
                self.failures.append(
                    ("gems", row["name"], reasons or f"Another variant failed for {key.metadata}")
                )
                continue
            self.pages["gems"].append(
                Projection(
                    "gems",
                    row["name"],
                    build.text[row["id"], row["variant"]],
                    key,
                    hold=reasons,
                )
            )


def _projection(topic: str, page: PageResult) -> Projection:
    if len(page.candidates) != 1 or page.candidates[0].blocked:
        raise ValueError(f"No single supported target for {page.out_file}")
    title = page.candidates[0].title
    text = page.render().strip()
    if not text:
        raise ValueError("Empty export")
    key = None
    if topic == "items":
        if not isinstance(page.text, WikiCondition):
            raise ValueError("Expected an Item condition")
        key = ItemKey.from_fields({k: str(v) for k, v in page.text.data.items() if v is not None})
    identity = getattr(page.text, "internal_name", None)
    if isinstance(page.text, WikiCondition) and page.text.data.get("id"):
        identity = str(page.text.data["id"])
    return Projection(topic, title, text, key, identity)


def _build_job(
    job: BatchJob, context: DataContext, topic: str, inventory: Inventory
) -> Iterator[Projection]:
    args = argparse.Namespace(
        quiet=True,
        format="template",
        store_images=False,
        english_file_link=False,
        include_gems=False,
        exclude_gems=True,
        re_id=None,
        patch=context.patch,
    )
    source = job.command.open(context.base_path, args, data_context=context)
    if topic == "uniques":
        inventory.sources[topic] = {
            "url": source.source,
            "fetched_at": source.fetched_at,
            "reference_only": True,
        }
    for number, (args.start, args.end) in enumerate(job.windows(source), 1):
        try:
            pages = job.command.build(source, args)
        except Exception as exc:
            inventory.failures.append(
                (topic, f"{job.name} rows {args.start}..{args.end}", f"{type(exc).__name__}: {exc}")
            )
            continue
        for page in pages:
            try:
                yield _projection(topic, page)
            except Exception as exc:
                inventory.failures.append(
                    (topic, page.out_file or job.name, f"{type(exc).__name__}: {exc}")
                )
        if number % 8 == 0:
            release_memory()


def build_inventory(
    context: DataContext, topics: set[str], output: Path, digest: str, debug: bool = False
) -> Inventory:
    inventory = Inventory()
    quiet = core.quiet
    core.quiet = not debug
    try:
        if "data" in topics:
            from PyPoE.cli.catalog import build_catalog

            if not quiet:
                print("Indexing client tables…", flush=True)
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
        if "gems" in topics:
            if not quiet:
                print("Building gems and checking client values…", flush=True)
            gems = project_gems(
                context, argparse.Namespace(debug=debug, quiet=True, patch=context.patch)
            )
            audit = gems.report(
                getattr(context.patch, "value", str(context.patch)), context.language, digest
            )
            (output / "gems.json").write_text(
                json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            inventory.add_gems(gems)
            del gems, audit
            release_memory()
        for job in release_jobs():
            topic = (
                "modules" if job.name.startswith("lua ") else _JOB_TOPICS.get(job.name, job.name)
            )
            if topic not in topics:
                continue
            if not quiet:
                print(f"Building {job.name}…", flush=True)
            try:
                inventory.pages[topic].extend(_build_job(job, context, topic, inventory))
            except Exception as exc:
                if debug:
                    raise
                inventory.failures.append((topic, job.name, f"{type(exc).__name__}: {exc}"))
            finally:
                release_memory()
    finally:
        core.quiet = quiet
    return inventory
