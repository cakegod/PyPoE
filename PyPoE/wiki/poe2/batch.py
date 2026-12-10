"""One-process runner for the working PoE 2 wiki builders.

The normal CLI starts a separate Python process for every builder. That repeats
the index, specification and translation setup for each one. This command runs
the builders in a fixed order in one process and prints one summary.

It never contacts the wiki. ``--wiki-dry-run`` is accepted for symmetry with
the single-builder commands, and the command is offline even when the flag is
omitted. The command renders every page once and discards the text.
"""

from __future__ import annotations

import argparse
import ctypes
import gc
import json
import os
import threading
import time
import traceback
from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass
from pathlib import Path

try:
    import resource
except ImportError:  # Windows
    resource = None

from PyPoE.cli import console as core
from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.wiki.poe2 import parser as wiki_parser
from PyPoE.wiki.poe2.page import PageResult
from PyPoE.wiki.poe2.runner import BatchJob, BuilderCommand

__all__ = ["AllCommandHandler"]


@dataclass(slots=True)
class PageCounts:
    pages: int = 0
    created: int = 0
    updated: int = 0
    blocked: int = 0
    failures: int = 0

    def add(self, other: PageCounts) -> None:
        self.pages += other.pages
        self.created += other.created
        self.updated += other.updated
        self.blocked += other.blocked
        self.failures += other.failures


@dataclass(frozen=True, slots=True)
class BuilderReport:
    name: str
    counts: PageCounts
    elapsed: float
    not_run: str | None = None


class MemorySampler:
    """Sample the current RSS so each builder gets its own peak."""

    def __init__(self) -> None:
        self.current = 0.0
        self.peak = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @staticmethod
    def _rss_mb() -> float:
        try:
            with open("/proc/self/statm", encoding="ascii") as handle:
                pages = int(handle.read().split()[1])
            return pages * os.sysconf("SC_PAGE_SIZE") / 1024.0 / 1024.0
        except (OSError, ValueError, IndexError):
            return 0.0

    def _run(self) -> None:
        while not self._stop.is_set():
            rss = self._rss_mb()
            if rss:
                self.current = rss
                self.peak = max(self.peak, rss)
            self._stop.wait(0.05)

    def reset(self) -> None:
        self.peak = self.current

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1)


def release_memory(level: int = 2, trim: bool = True) -> None:
    """Drop cyclic result objects and return freed heap pages to the OS."""
    gc.collect(level)
    if not trim:
        return
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.malloc_trim(0)
    except (AttributeError, OSError):
        pass


class AllCommandHandler:
    def __init__(
        self,
        sub_parser: argparse._SubParsersAction[argparse.ArgumentParser],
        *,
        wiki_parser: argparse.ArgumentParser,
        jobs: Sequence[BatchJob],
    ) -> None:
        self.wiki_parser = wiki_parser
        self.jobs = jobs
        self.parser = sub_parser.add_parser(
            "all",
            help="Run every working PoE 2 builder in one process.",
            description=(
                "Run items, uniques, mods, passives, areas, incursions, Lua modules "
                "and ascendancies in one process. Skill gems are skipped because the "
                "Skill: namespace has no pages. The command is offline and never "
                "writes to the wiki."
            ),
            epilog=(
                "Examples:\n"
                "  pypoe_exporter poe2wiki all --wiki-dry-run\n"
                "  pypoe_exporter poe2wiki all --wiki-dry-run --wiki-titles titles.json\n"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        self.parser.set_defaults(func=self.run)
        self.parser.add_argument(
            "--wiki-dry-run",
            "--dry-run",
            dest="all_dry_run",
            action="store_true",
            help="Run without writing anything. This is the default.",
        )
        self.parser.add_argument(
            "--wiki-titles",
            type=Path,
            help=(
                "JSON snapshot of existing page titles. When supplied, the summary "
                "counts created and updated pages. Without it those two columns are '-'."
            ),
        )
        self.parser.add_argument(
            "--fail-fast",
            action="store_true",
            help="Stop at the first builder failure, including a rendering error.",
        )

    def _existing_titles(self, path: Path | None) -> set[str] | None:
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                data: object = json.load(handle)
        except (OSError, ValueError) as exc:
            raise ValueError("could not read --wiki-titles %s: %s" % (path, exc)) from exc
        titles = set()
        if isinstance(data, dict):
            for values in data.values():
                if isinstance(values, list):
                    titles.update(self._title_key(str(value)) for value in values)
                elif isinstance(values, str):
                    titles.add(self._title_key(values))
        elif isinstance(data, list):
            titles.update(self._title_key(str(value)) for value in data)
        else:
            raise ValueError("--wiki-titles must contain a JSON object or list")
        return titles

    @staticmethod
    def _title_key(title: str) -> str:
        """Match MediaWiki's first-letter case rules for a title."""
        if ":" in title:
            prefix, name = title.split(":", 1)
            if name:
                name = name[0].upper() + name[1:]
            return prefix + ":" + name
        return title[:1].upper() + title[1:] if title else title

    def _render_result(
        self, result: Iterable[PageResult], titles: Set[str] | None, fail_fast: bool = False
    ) -> PageCounts:
        counts = PageCounts()
        for row in result:
            try:
                row.render()
            except Exception as exc:
                counts.failures += 1
                console(f"Failed to render a page: {exc}", msg=Msg.error)
                if fail_fast:
                    break
                continue
            for candidate in row.candidates:
                counts.pages += 1
                if candidate.blocked:
                    counts.blocked += 1
                elif titles is not None:
                    if self._title_key(candidate.title) in titles:
                        counts.updated += 1
                    else:
                        counts.created += 1
        return counts

    def run(self, args: argparse.Namespace) -> int:
        try:
            titles = self._existing_titles(args.wiki_titles)
        except ValueError as exc:
            console(str(exc), msg=Msg.error)
            return 1

        try:
            base_path = wiki_parser._get_poe2_data_path("")
        except (OSError, ValueError) as exc:
            console(f"Could not find PoE 2 data: {exc}", msg=Msg.error)
            return 1

        console("PoE 2 data: %s" % base_path)
        data_context = wiki_parser.DataContext(base_path, config.option.get("language", "English"))

        results: list[BuilderReport] = []
        old_quiet = core.quiet
        core.quiet = True
        sampler = MemorySampler() if os.environ.get("PYPOE_ALL_MEMORY") else None
        trace_memory = bool(os.environ.get("PYPOE_ALL_TRACEMALLOC"))
        if trace_memory:
            import tracemalloc

            tracemalloc.start()
        started = time.perf_counter()
        try:
            for builder in self.jobs:
                if os.environ.get("PYPOE_ALL_DEBUG"):
                    print("START %s" % builder.name, flush=True)
                if sampler:
                    sampler.reset()
                builder_started = time.perf_counter()
                counts = PageCounts()
                error: str | None = None
                not_run: str | None = None
                if builder.optional_file and not os.path.isfile(builder.optional_file):
                    elapsed = time.perf_counter() - builder_started
                    not_run = "missing data file %s" % builder.optional_file
                else:
                    try:
                        parsed_args = self.wiki_parser.parse_args(builder.argv)
                        parsed_args.quiet = True
                        command: object = parsed_args.builder_command
                        if not isinstance(command, BuilderCommand):
                            raise TypeError(f"{builder.name}: not a builder command")
                        source = command.open(base_path, parsed_args, data_context=data_context)
                        if sampler:
                            print(
                                "INIT %s %.1f MB" % (builder.name, sampler.current),
                                flush=True,
                            )
                        if builder.chunk and builder.table is not None:
                            try:
                                total_rows = len(source.rr[builder.table].table_data)
                            except FileNotFoundError:
                                if not builder.optional_table:
                                    raise
                                total_rows = 0
                                not_run = f"optional table {builder.table} missing"
                            starts = range(0, total_rows, builder.chunk)
                        else:
                            starts = (None,)
                        for chunk_number, start in enumerate(starts, 1):
                            if start is not None:
                                parsed_args.start = start
                                parsed_args.end = min(start + builder.chunk, total_rows)
                            result = command.build(source, parsed_args)
                            try:
                                counts.add(
                                    self._render_result(result, titles, fail_fast=args.fail_fast)
                                )
                            finally:
                                del result
                            if counts.failures and args.fail_fast:
                                break
                            if chunk_number % 8 == 0:
                                release_memory()
                            elif chunk_number % 4 == 0:
                                release_memory(level=0, trim=False)
                    except Exception as exc:
                        counts.failures += 1
                        error = "%s: %s (data root: %s)" % (
                            type(exc).__name__,
                            exc,
                            base_path,
                        )
                        if getattr(args, "debug", False):
                            core.quiet = old_quiet
                            console(traceback.format_exc(), msg=Msg.error)
                            core.quiet = True
                    finally:
                        # Release the builder and its pages before the next job;
                        # the per-run context retains only the shared data caches.
                        source = None
                        release_memory()

                    elapsed = time.perf_counter() - builder_started
                    if os.environ.get("PYPOE_ALL_DEBUG"):
                        print("TIME %s %.1fs" % (builder.name, elapsed), flush=True)
                    if sampler:
                        print(
                            "PEAK %s %.1f MB" % (builder.name, sampler.peak),
                            flush=True,
                        )
                    if trace_memory:
                        current, peak = tracemalloc.get_traced_memory()
                        snapshot = tracemalloc.take_snapshot()
                        print(
                            "TRACE %s current=%.1f peak=%.1f MB"
                            % (builder.name, current / 1048576.0, peak / 1048576.0),
                            flush=True,
                        )
                        for stat in snapshot.statistics("lineno")[:10]:
                            print("TRACE %s" % stat, flush=True)
                results.append(BuilderReport(builder.name, counts, elapsed, not_run))
                if error:
                    core.quiet = old_quiet
                    console("Builder %s failed: %s" % (builder.name, error), msg=Msg.error)
                    core.quiet = True
                if counts.failures and args.fail_fast:
                    break
        finally:
            core.quiet = old_quiet
            if sampler:
                sampler.stop()
            if trace_memory:
                tracemalloc.stop()

        total_time = time.perf_counter() - started
        if resource is not None:
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        else:
            peak = 0.0
        failed = any(row.counts.failures for row in results)
        self._print_summary(results, total_time, peak, titles is not None)
        return 1 if failed else 0

    @staticmethod
    def _print_summary(
        results: Sequence[BuilderReport], total_time: float, peak_mb: float, titles_supplied: bool
    ) -> None:
        console("PoE 2 builder summary")
        console(
            "%-22s %8s %7s %7s %8s %8s %9s"
            % ("Builder", "Pages", "New", "Update", "Blocked", "Failures", "Time")
        )
        console("-" * 79)
        totals = PageCounts()
        for row in results:
            new = str(row.counts.created) if titles_supplied else "-"
            updated = str(row.counts.updated) if titles_supplied else "-"
            console(
                "%-22s %8d %7s %7s %8d %8d %8.1fs"
                % (
                    row.name,
                    row.counts.pages,
                    new,
                    updated,
                    row.counts.blocked,
                    row.counts.failures,
                    row.elapsed,
                )
            )
            totals.add(row.counts)
        console("-" * 79)
        console(
            "%-22s %8d %7s %7s %8d %8d %8.1fs"
            % (
                "TOTAL",
                totals.pages,
                totals.created if titles_supplied else "-",
                totals.updated if titles_supplied else "-",
                totals.blocked,
                totals.failures,
                total_time,
            )
        )
        if peak_mb:
            console("Peak memory: %.1f MB" % peak_mb)
        else:
            console("Peak memory: not available on this platform")
        for row in results:
            if row.not_run:
                console("Not run: %s (%s)" % (row.name, row.not_run), msg=Msg.warning)
        console(
            "Not run: skill gems (1,148 pages; Skill: namespace has no pages on poe2wiki).",
            msg=Msg.warning,
        )
        if not titles_supplied:
            console(
                "Created and updated are '-' because no --wiki-titles snapshot was supplied.",
                msg=Msg.warning,
            )
