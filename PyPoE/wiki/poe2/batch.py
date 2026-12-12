"""Run the PoE 2 release export suite with one shared data context."""

from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import json
import os
import re
import struct
import threading
import time
import traceback
from collections.abc import Generator, Iterable, Sequence, Set
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

try:
    import resource
except ImportError:  # Windows
    resource = None

from PyPoE.cli import console as core
from PyPoE.cli.console import Msg, console
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2 import parser as wiki_parser
from PyPoE.wiki.poe2.page import PageResult
from PyPoE.wiki.poe2.runner import BatchJob

__all__ = ["AllCommandHandler", "PageDigest", "capture_pages", "encode_page"]


def encode_page(title: str, body: bytes) -> bytes:
    """Frame the UTF-8 title and text with little-endian byte lengths."""
    name = title.encode()
    return struct.pack("<I", len(name)) + name + struct.pack("<I", len(body)) + body


class PageDigest:
    """Hash pages in builder order without retaining rendered text."""

    def __init__(self) -> None:
        self._hash = hashlib.sha256()
        self.pages = self.byte_count = self.failures = 0

    @property
    def sha256(self) -> str:
        return self._hash.hexdigest()

    def update(self, frame: bytes) -> None:
        self._hash.update(frame)
        self.pages += 1
        self.byte_count += len(frame)


_capture: ContextVar[PageDigest | None] = ContextVar("page_digest", default=None)


@contextmanager
def capture_pages() -> Generator[PageDigest, None, None]:
    """Measure a CLI run in this context, including summary-only exports."""
    digest = PageDigest()
    token = _capture.set(digest)
    try:
        yield digest
    finally:
        _capture.reset(token)


class PageFiles:
    def __init__(self, directory: Path, stack: ExitStack) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self.stream = stack.enter_context((directory / "pages.stream").open("wb"))
        self.manifest = stack.enter_context((directory / "pages.jsonl").open("w", encoding="utf-8"))
        self.digest = _capture.get() or PageDigest()

    def write(self, title: str, body: bytes) -> None:
        frame = encode_page(title, body)
        safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", title).strip(" .")
        name = f"{self.digest.pages + 1:05d}_{(safe or 'page')[:150]}.wiki"
        (self.directory / name).write_bytes(body)
        entry = {"title": title, "file": name, "text_bytes": len(body)}
        self.manifest.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.stream.write(frame)
        self.digest.update(frame)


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


def add_batch_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = "Render the PoE 2 release export suite offline; never edits the wiki."
    parser.epilog = "Example:\n  pypoe export all -o out"
    parser.add_argument(
        "--wiki-titles", type=Path, help="JSON title snapshot for new/existing counts"
    )
    parser.add_argument(
        "--fail-fast", action="store_true", help="Stop at the first builder or render failure"
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_dir",
        metavar="DIR",
        type=Path,
        help="Write pages and a manifest here (default: summary only)",
    )
    parser.set_defaults(func=run_batch, needs_config=True)


def run_batch(args: argparse.Namespace) -> int:
    from PyPoE.wiki.poe2.builders import release_jobs

    return AllCommandHandler(release_jobs()).run(args)


class AllCommandHandler:
    def __init__(self, jobs: Sequence[BatchJob]) -> None:
        self.jobs = jobs

    def _existing_titles(self, path: Path | None) -> set[str] | None:
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                data: object = json.load(handle)
        except (OSError, ValueError) as exc:
            raise ValueError("could not read --wiki-titles %s: %s" % (path, exc)) from exc
        if isinstance(data, list):
            return {self._title_key(str(title)) for title in data}
        if not isinstance(data, dict):
            raise ValueError("--wiki-titles must contain a JSON object or list")
        titles = set()
        for values in data.values():
            if isinstance(values, str):
                titles.add(self._title_key(values))
            elif isinstance(values, list):
                titles.update(self._title_key(str(title)) for title in values)
        return titles

    @staticmethod
    def _title_key(title: str) -> str:
        """Capitalize the first letter after an optional MediaWiki namespace."""
        prefix, separator, name = title.partition(":")
        if not separator:
            prefix, name = "", title
        return prefix + separator + name[:1].upper() + name[1:]

    def _render_result(
        self,
        result: Iterable[PageResult],
        titles: Set[str] | None,
        fail_fast: bool = False,
        files: PageFiles | None = None,
    ) -> PageCounts:
        counts = PageCounts()
        capture = _capture.get()
        for row in result:
            try:
                text = row.render()
            except Exception as exc:
                counts.failures += 1
                console(f"Failed to render a page: {exc}", msg=Msg.error)
                if fail_fast:
                    break
                continue
            for candidate in row.candidates:
                if files:
                    files.write(candidate.title, text.encode())
                elif capture:
                    capture.update(encode_page(candidate.title, text.encode()))
                counts.pages += 1
                if candidate.blocked:
                    counts.blocked += 1
                elif titles is not None:
                    if self._title_key(candidate.title) in titles:
                        counts.updated += 1
                    else:
                        counts.created += 1
        if capture:
            capture.failures += counts.failures
        return counts

    def _build(
        self,
        job: BatchJob,
        data: wiki_parser.DataContext,
        counts: PageCounts,
        titles: Set[str] | None,
        fail_fast: bool,
        files: PageFiles | None,
        sampler: MemorySampler | None,
    ) -> str | None:
        source, args = job.open(data)
        if sampler:
            print(f"INIT {job.name} {sampler.current:.1f} MB", flush=True)
        try:
            windows = job.windows(source)
        except FileNotFoundError:
            if job.optional_table:
                return f"optional table {job.table} missing"
            raise
        for number, (args.start, args.end) in enumerate(windows, 1):
            counts.add(
                self._render_result(job.command.build(source, args), titles, fail_fast, files)
            )
            if counts.failures and fail_fast:
                break
            if number % 8 == 0:
                release_memory()
            elif number % 4 == 0:
                release_memory(level=0, trim=False)
        return None

    def run(self, args: argparse.Namespace) -> int:
        titles = self._existing_titles(args.wiki_titles)
        base_path = wiki_parser._get_poe2_data_path(None, args)
        console(f"PoE 2 data: {base_path}")
        data = wiki_parser.DataContext(base_path, get_language(), getattr(args, "patch", None))
        directory = getattr(args, "output_dir", None)
        if directory is not None and directory.exists() and any(directory.iterdir()):
            console(f"Output directory is not empty: {directory}", msg=Msg.error)
            return 1

        results: list[BuilderReport] = []
        debug = os.environ.get("PYPOE_ALL_DEBUG")
        trace = os.environ.get("PYPOE_ALL_TRACEMALLOC")
        started = time.perf_counter()
        with core.quiet_mode() as quiet, ExitStack() as stack:
            files = PageFiles(directory, stack) if directory is not None else None
            sampler = MemorySampler() if os.environ.get("PYPOE_ALL_MEMORY") else None
            if sampler:
                stack.callback(sampler.stop)
            if trace:
                import tracemalloc

                if not tracemalloc.is_tracing():
                    tracemalloc.start()
                    stack.callback(tracemalloc.stop)

            for index, job in enumerate(self.jobs, 1):
                if not quiet:
                    print(f"[{index}/{len(self.jobs)}] Building {job.name}…", flush=True)
                if debug:
                    print(f"START {job.name}", flush=True)
                if sampler:
                    sampler.reset()
                start = time.perf_counter()
                counts = PageCounts()
                if job.optional_file and not job.optional_file.is_file():
                    reason = f"missing data file {job.optional_file}"
                    results.append(
                        BuilderReport(job.name, counts, time.perf_counter() - start, reason)
                    )
                    continue

                reason = None
                try:
                    reason = self._build(job, data, counts, titles, args.fail_fast, files, sampler)
                except Exception as exc:
                    counts.failures += 1
                    if getattr(args, "debug", False):
                        console(traceback.format_exc(), msg=Msg.error)
                    console(
                        f"Builder {job.name} failed: {type(exc).__name__}: {exc} (data root: {base_path})",
                        msg=Msg.error,
                    )
                finally:
                    release_memory()

                elapsed = time.perf_counter() - start
                results.append(BuilderReport(job.name, counts, elapsed, reason))
                if debug:
                    print(f"TIME {job.name} {elapsed:.1f}s", flush=True)
                if sampler:
                    print(f"PEAK {job.name} {sampler.peak:.1f} MB", flush=True)
                if trace:
                    current, peak = tracemalloc.get_traced_memory()
                    print(
                        f"TRACE {job.name} current={current / 1048576:.1f} peak={peak / 1048576:.1f} MB",
                        flush=True,
                    )
                    for stat in tracemalloc.take_snapshot().statistics("lineno")[:10]:
                        print(f"TRACE {stat}", flush=True)
                if counts.failures and args.fail_fast:
                    break

        total_time = time.perf_counter() - started
        if resource is not None:
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        else:
            peak = 0.0
        failed = any(row.counts.failures for row in results)
        self._print_summary(results, total_time, peak, titles is not None)
        if files:
            status = "INCOMPLETE" if failed else "WROTE"
            digest = files.digest
            print(
                f"{status} {digest.pages} pages STREAM_BYTES {digest.byte_count} "
                f"SHA256 {digest.sha256} in {directory}"
            )
        return int(failed)

    @staticmethod
    def _print_summary(
        results: Sequence[BuilderReport], total_time: float, peak_mb: float, titles_supplied: bool
    ) -> None:
        print("PoE 2 builder summary")
        print(
            "%-22s %8s %7s %7s %8s %8s %9s"
            % ("Builder", "Pages", "New", "Update", "Blocked", "Failures", "Time")
        )
        print("-" * 79)

        def print_row(name: str, counts: PageCounts, elapsed: float) -> None:
            new = counts.created if titles_supplied else "-"
            updated = counts.updated if titles_supplied else "-"
            print(
                f"{name:<22} {counts.pages:8} {new:>7} {updated:>7} {counts.blocked:8} "
                f"{counts.failures:8} {elapsed:8.1f}s"
            )

        totals = PageCounts()
        for row in results:
            print_row(row.name, row.counts, row.elapsed)
            totals.add(row.counts)
        print("-" * 79)
        print_row("TOTAL", totals, total_time)
        if peak_mb:
            print("Peak memory: %.1f MB" % peak_mb)
        else:
            print("Peak memory: not available on this platform")
        for row in results:
            if row.not_run:
                print("Not run: %s (%s)" % (row.name, row.not_run))
        print(
            "Not run: skill gems (Skill: namespace has no pages on poe2wiki).",
        )
        if not titles_supplied:
            print(
                "Created and updated are '-' because no --wiki-titles snapshot was supplied.",
            )
