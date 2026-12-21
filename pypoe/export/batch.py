"""Stream a local export suite through one shared data context."""

import gc
import json
import os
import re
import struct
import sys
import threading
import time
import traceback
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, replace
from pathlib import Path

try:
    import resource
except ImportError:  # Windows
    resource = None

from typing import TYPE_CHECKING, TypedDict, Unpack, cast

from pypoe.export import context as export_context
from pypoe.export.context import get_language
from pypoe.export.page_stream import PageDigest, encode_page
from pypoe.game.source.discovery import resolve_data_root
from pypoe.game.storage.common import ParserError
from pypoe.support import diagnostics
from pypoe.support.atomic import atomic_output
from pypoe.support.diagnostics import Msg, console
from pypoe.support.options import validate_options
from pypoe.support.progress import report_progress
from pypoe.support.sites import SITES, Site

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable, Sequence
    from collections.abc import Set as AbstractSet
    from typing import BinaryIO, TextIO

    from pypoe.export.draft import Draft
    from pypoe.export.jobs import BatchJob
    from pypoe.game.source.builds import PatchVersion

__all__ = ["Batch", "PageDigest", "capture_pages", "encode_page"]


_capture: ContextVar[PageDigest | None] = ContextVar("page_digest", default=None)
_POE2 = 2
_PAIR_LENGTH = 2
_BUILD_FAILURES = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    RuntimeError,
    IndexError,
    ParserError,
    struct.error,
)


def _write_stream(stream: TextIO, line: str) -> None:
    payload = line + "\n"
    written = cast("int | None", stream.write(payload))
    if written is not None and written != len(payload):
        raise OSError("Short write to output stream")
    stream.flush()


def _stdout(line: str) -> None:
    _write_stream(sys.stdout, line)


def _stderr(line: str) -> None:
    _write_stream(sys.stderr, line)


def _schedule_exit(stack: ExitStack, callback: Callable[[], object]) -> None:
    scheduled = stack.callback(callback)
    if not callable(scheduled):
        raise TypeError("ExitStack did not return the registered callback")


@contextmanager
def capture_pages(digest: PageDigest | None = None) -> Generator[PageDigest]:
    """Measure a CLI run in this context, including summary-only exports.

    Yields:
        The computed value.
    """
    digest = digest or PageDigest()
    token = _capture.set(digest)
    try:
        yield digest
    finally:
        _capture.reset(token)


class PageFiles:
    directory: Path
    stream: BinaryIO
    manifest: TextIO
    digest: PageDigest

    def __init__(self, directory: Path, stack: ExitStack) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self.stream = stack.enter_context((directory / "pages.stream").open("wb"))
        self.manifest = stack.enter_context((directory / "pages.jsonl").open("w", encoding="utf-8"))
        self.digest = _capture.get() or PageDigest()

    def write(self, title: str | None, body: bytes, row: Draft) -> None:
        # Empty stream titles designate local drafts, never wiki destinations.
        frame = encode_page(title or "", body)
        safe = re.sub(r"[^A-Za-z0-9._ -]+", "_", title or row.title or "").strip(" .")
        name = f"{self.digest.pages + 1:05d}_{(safe or 'page')[:150]}.wiki"
        written = (self.directory / name).write_bytes(body)
        if written != len(body):
            raise OSError(f"Short write for {name}: {written} of {len(body)} bytes")
        entry = {"title": title, "file": name, "text_bytes": len(body)}
        if title is None:
            entry["draft_name"] = row.title
        if bool(row.hold):
            entry["review"] = row.hold
        manifest_line = json.dumps(entry, ensure_ascii=False) + "\n"
        if self.manifest.write(manifest_line) != len(manifest_line):
            raise OSError(f"Short write for manifest entry {name}")
        if self.stream.write(frame) != len(frame):
            raise OSError(f"Short write for page stream entry {name}")
        self.digest.update(frame)
        report_progress("Writing drafts", self.digest.pages, unit="pages")


@dataclass(slots=True)
class PageCounts:
    pages: int = 0
    created: int = 0
    updated: int = 0
    blocked: int = 0
    failures: int = 0
    local_drafts: int = 0
    held: int = 0
    skipped: int = 0

    @property
    def gaps(self) -> bool:
        return bool(self.failures or self.blocked or self.held or self.skipped or self.local_drafts)

    def add(self, other: PageCounts) -> None:
        self.pages += other.pages
        self.created += other.created
        self.updated += other.updated
        self.blocked += other.blocked
        self.failures += other.failures
        self.local_drafts += other.local_drafts
        self.held += other.held
        self.skipped += other.skipped


@dataclass(frozen=True, slots=True)
class BuilderReport:
    name: str
    counts: PageCounts
    elapsed: float
    not_run: str | None = None


class MemorySampler:
    """Sample the current RSS so each builder gets its own peak."""

    current: float
    peak: float
    _stop: threading.Event
    _thread: threading.Thread

    def __init__(self) -> None:
        self.current = 0.0
        self.peak = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @staticmethod
    def _rss_mb() -> float:
        if sys.platform == "win32":
            return 0.0
        try:
            pages = int(Path("/proc/self/statm").read_text(encoding="ascii").split()[1])
            return pages * os.sysconf("SC_PAGE_SIZE") / 1024.0 / 1024.0
        except OSError, ValueError, IndexError:
            return 0.0

    def _run(self) -> None:
        while True:
            rss = self._rss_mb()
            if bool(rss):
                self.current = rss
                self.peak = max(self.peak, rss)
            if self._stop.wait(0.05):
                break

    def reset(self) -> None:
        self.peak = self.current

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1)


def _peak_mb(value: float, platform: str = sys.platform) -> float:
    """Normalize ru_maxrss: macOS reports bytes, Linux reports KiB.

    Returns:
        The computed value.
    """
    return value / (1048576.0 if platform == "darwin" else 1024.0)


class BatchRunOptions(TypedDict, total=False):
    game: int
    data_dir: str | None
    patch: PatchVersion | None
    title_snapshot: Path | None
    directory: Path | None
    fail_fast: bool
    debug: bool


@dataclass(frozen=True, slots=True)
class _RunConfig:
    game: int = 2
    data_dir: str | None = None
    patch: PatchVersion | None = None
    title_snapshot: Path | None = None
    directory: Path | None = None
    fail_fast: bool = False
    debug: bool = False


@dataclass(frozen=True, slots=True)
class _RunSetup:
    config: _RunConfig
    site: Site
    titles: AbstractSet[str] | None
    base_path: str
    data: export_context.DataContext
    debug: bool
    trace: str | None


@dataclass(frozen=True, slots=True)
class _FinalizeContext:
    game: int
    directory: Path | None
    titles_supplied: bool


@dataclass(frozen=True, slots=True)
class _BuildEnvironment:
    titles: AbstractSet[str] | None
    files: PageFiles | None
    sampler: MemorySampler | None
    site: Site
    fail_fast: bool
    debug: bool
    trace: str | None
    quiet: bool
    base_path: str


def _run_config(options: BatchRunOptions) -> _RunConfig:
    return _RunConfig(
        game=options.get("game", 2),
        data_dir=options.get("data_dir"),
        patch=options.get("patch"),
        title_snapshot=options.get("title_snapshot"),
        directory=options.get("directory"),
        fail_fast=options.get("fail_fast", False),
        debug=options.get("debug", False),
    )


def _peak_memory_mb() -> float:
    if sys.platform == "win32" or resource is None:
        return 0.0
    return _peak_mb(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def _open_stack(
    setup: _RunSetup, stack: ExitStack
) -> tuple[PageFiles | None, MemorySampler | None]:
    directory = setup.config.directory
    files = PageFiles(directory, stack) if directory is not None else None
    sampler = MemorySampler() if bool(os.environ.get("PYPOE_ALL_MEMORY")) else None
    if bool(sampler):
        _schedule_exit(stack, sampler.stop)
    if bool(setup.trace):
        import tracemalloc

        if not tracemalloc.is_tracing():
            tracemalloc.start()
            _schedule_exit(stack, tracemalloc.stop)
    return files, sampler


def _write_trace(trace: str | None, job_name: str) -> None:
    if not bool(trace):
        return
    import tracemalloc

    current, peak = tracemalloc.get_traced_memory()
    _stderr(f"TRACE {job_name} current={current / 1048576:.1f} peak={peak / 1048576:.1f} MB")
    for stat in tracemalloc.take_snapshot().statistics("lineno")[:10]:
        _stderr(f"TRACE {stat}")


def _coverage_report(
    results: list[BuilderReport], game: int, jobs: Sequence[BatchJob]
) -> tuple[dict[str, object], bool]:
    failed = any(row.counts.failures for row in results)
    exclusions = (
        ["skill gems"] if game == _POE2 and any(job.name == "items" for job in jobs) else []
    )
    report: dict[str, object] = {
        "execution_complete": not failed,
        "coverage_complete": not bool(exclusions)
        and not any(bool(r.not_run) or r.counts.gaps for r in results),
        "excluded": exclusions,
        "jobs": [asdict(r) for r in results],
    }
    return report, failed


def _write_stream_report(
    files: PageFiles,
    report: dict[str, object],
    directory: Path | None,
    *,
    failed: bool,
) -> None:
    # Finalize only after the manifest and stream have closed successfully.
    with atomic_output(files.directory / "report.json") as path:
        report_text = json.dumps(report, indent=2) + "\n"
        if path.write_text(report_text, encoding="utf-8") != len(report_text):
            raise OSError("Short write for report.json")
    status = "INCOMPLETE" if failed else "WROTE"
    digest = files.digest
    _stdout(
        f"{status} {digest.pages} pages STREAM_BYTES {digest.byte_count} SHA256 {digest.sha256} in {directory}"
    )


class Batch:
    jobs: Sequence[BatchJob]

    def __init__(self, jobs: Sequence[BatchJob]) -> None:
        self.jobs = jobs

    def _existing_titles(self, path: Path | None, site: Site = SITES[2]) -> set[str] | None:
        if not bool(path):
            return None
        try:
            with Path(path).open(encoding="utf-8") as handle:
                data = cast("object", json.load(handle))
        except (OSError, ValueError) as exc:
            raise ValueError(f"could not read --wiki-titles {path}: {exc}") from exc
        if isinstance(data, list):
            items = cast("list[object]", data)
            return {self._title_key(str(title), site) for title in items}
        if type(data) is not dict:
            raise ValueError("--wiki-titles must contain a JSON object or list")
        mapping = cast("dict[str, object]", data)
        titles: set[str] = set()
        for values in mapping.values():
            if isinstance(values, str):
                titles.add(self._title_key(values, site))
            elif isinstance(values, list):
                entries = cast("list[object]", values)
                titles.update(self._title_key(str(title), site) for title in entries)
        return titles

    @staticmethod
    def _title_key(title: str, site: Site = SITES[2]) -> str:
        return site.normalize(title)[0]

    @staticmethod
    def _result_issues(result: object, name: str) -> list[tuple[str, str]]:
        raw = getattr(result, name, ())
        if not isinstance(raw, (list, tuple)):
            return []
        pairs: list[tuple[str, str]] = []
        for entry in cast("list[object] | tuple[object, ...]", raw):
            if isinstance(entry, tuple):
                pair = cast("tuple[object, ...]", entry)
                if len(pair) == _PAIR_LENGTH:
                    label, reason = pair
                    pairs.append((str(label), str(reason)))
        return pairs

    def _render_result(
        self,
        result: Iterable[Draft],
        titles: AbstractSet[str] | None,
        files: PageFiles | None = None,
        site: Site | None = None,
    ) -> PageCounts:
        site = site or SITES[2]
        skipped = self._result_issues(result, "skipped")
        failures = self._result_issues(result, "failures")
        counts = PageCounts(skipped=len(skipped), failures=len(failures))
        capture = _capture.get()
        for name, reason in failures:
            console(f"Failed to render {name}: {reason}", msg=Msg.error)
        for row in result:
            if not bool(row.title):
                counts.skipped += 1
                continue
            body = row.text.encode() if bool(bool(files) or capture) else b""
            for title in row.titles or (None,):
                if bool(files):
                    files.write(title, body, row)
                elif bool(capture):
                    capture.update(encode_page(title or "", body))
                self._count_title(counts, row, title, titles, site)
        if bool(capture):
            capture.failures += counts.failures
        return counts

    @staticmethod
    def _count_title(
        counts: PageCounts,
        row: Draft,
        title: str | None,
        titles: AbstractSet[str] | None,
        site: Site,
    ) -> None:
        counts.pages += 1
        counts.held += int(bool(row.hold))
        if title is None:
            counts.local_drafts += 1
        elif row.game == _POE2 and title.startswith(("Skill:", "Monster:")):
            counts.blocked += 1
        elif titles is not None:
            if Batch._title_key(title, site) in titles:
                counts.updated += 1
            else:
                counts.created += 1

    def _build(
        self,
        job: BatchJob,
        data: export_context.DataContext,
        counts: PageCounts,
        env: _BuildEnvironment,
    ) -> str | None:
        source, args = job.open(
            data, item_scope="items" if data.game == _POE2 and job.name == "items" else None
        )
        if bool(env.sampler):
            _stderr(f"INIT {job.name} {env.sampler.current:.1f} MB")
        try:
            windows = job.windows(source)
        except FileNotFoundError:
            if job.optional_table:
                return f"optional table {job.table} missing"
            raise
        for start, end in windows:
            counts.add(
                self._render_result(
                    job.command.build(source, replace(args, start=start, end=end)),
                    env.titles,
                    env.files,
                    env.site,
                )
            )
            if bool(counts.failures) and env.fail_fast:
                break
        return None

    def _run_job(
        self,
        data: export_context.DataContext,
        env: _BuildEnvironment,
        job: BatchJob,
        index: int,
    ) -> BuilderReport:
        if not env.quiet:
            _stderr(f"[{index}/{len(self.jobs)}] Building {job.name}…")
        if env.debug:
            _stderr(f"START {job.name}")
        if bool(env.sampler):
            env.sampler.reset()
        start = time.perf_counter()
        counts = PageCounts()
        if bool(job.optional_file) and not job.optional_file.is_file():
            reason = f"missing data file {job.optional_file}"
            return BuilderReport(job.name, counts, time.perf_counter() - start, reason)
        reason = None
        try:
            reason = self._build(job, data, counts, env)
        except _BUILD_FAILURES as exc:
            counts.failures += 1
            if env.debug:
                console(traceback.format_exc(), msg=Msg.error)
            console(
                f"Builder {job.name} failed: {type(exc).__name__}: {exc} (data root: {env.base_path})",
                msg=Msg.error,
            )
        elapsed = time.perf_counter() - start
        report = BuilderReport(job.name, counts, elapsed, reason)
        if env.debug:
            _stderr(f"TIME {job.name} {elapsed:.1f}s")
        if bool(env.sampler):
            _stderr(f"PEAK {job.name} {env.sampler.peak:.1f} MB")
        _write_trace(env.trace, job.name)
        return report

    def _run_jobs(
        self,
        data: export_context.DataContext,
        env: _BuildEnvironment,
        results: list[BuilderReport],
    ) -> None:
        for index, job in enumerate(self.jobs, 1):
            report = self._run_job(data, env, job, index)
            results.append(report)
            if bool(report.counts.failures) and env.fail_fast:
                break

    def _make_setup(self, options: BatchRunOptions) -> _RunSetup | None:
        config = _run_config(options)
        site = SITES[config.game]
        titles = self._existing_titles(config.title_snapshot, site)
        base_path = str(
            resolve_data_root(
                poe2=config.game == _POE2, data_dir=config.data_dir, patch=config.patch
            )
        )
        console(f"PoE {config.game} data: {base_path}")
        data = export_context.DataContext(base_path, get_language(), config.patch, game=config.game)
        directory = config.directory
        if directory is not None and directory.exists() and any(directory.iterdir()):
            console(f"Output directory is not empty: {directory}", msg=Msg.error)
            return None
        debug = config.debug or bool(os.environ.get("PYPOE_ALL_DEBUG"))
        trace = os.environ.get("PYPOE_ALL_TRACEMALLOC")
        return _RunSetup(config, site, titles, base_path, data, debug, trace)

    def _finalize_run(
        self,
        context: _FinalizeContext,
        files: PageFiles | None,
        results: list[BuilderReport],
        started: float,
    ) -> int:
        total_time = time.perf_counter() - started
        peak = _peak_memory_mb()
        results.extend(
            BuilderReport(job.name, PageCounts(), 0, "stopped after failure")
            for job in self.jobs[len(results) :]
        )
        self._print_summary(
            results, total_time, peak, context.game, titles_supplied=context.titles_supplied
        )
        report, failed = _coverage_report(results, context.game, self.jobs)
        if not bool(report["coverage_complete"]):
            _stdout("Coverage incomplete. Check skipped, held, local-only and excluded records.")
        if bool(files):
            _write_stream_report(files, report, context.directory, failed=failed)
        return int(failed)

    def run(self, **options: Unpack[BatchRunOptions]) -> int:
        validate_options("Batch.run", options, BatchRunOptions)
        setup = self._make_setup(options)
        if setup is None:
            return 1
        started = time.perf_counter()
        results: list[BuilderReport] = []
        with diagnostics.quiet_mode() as quiet, ExitStack() as stack:
            files, sampler = _open_stack(setup, stack)
            env = _BuildEnvironment(
                titles=setup.titles,
                files=files,
                sampler=sampler,
                site=setup.site,
                fail_fast=setup.config.fail_fast,
                debug=setup.debug,
                trace=setup.trace,
                quiet=quiet,
                base_path=setup.base_path,
            )
            self._run_jobs(setup.data, env, results)
        # Rows refer back to their tables. Release those cycles once the shared
        # context is no longer needed, before another export can start.
        context = _FinalizeContext(
            game=setup.config.game,
            directory=setup.config.directory,
            titles_supplied=setup.titles is not None,
        )
        del setup
        if gc.collect() < 0:
            raise RuntimeError("Garbage collection returned a negative count")
        return self._finalize_run(context, files, results, started)

    @staticmethod
    def _print_summary(
        results: Sequence[BuilderReport],
        total_time: float,
        peak_mb: float,
        game: int,
        *,
        titles_supplied: bool,
    ) -> None:
        _stdout(f"PoE {game} builder summary")
        _stdout(
            f"{'Builder':<22} {'Pages':>8} {'New':>7} {'Update':>7} {'Blocked':>8} {'Failures':>8} {'Time':>9}"
        )
        _stdout("-" * 79)

        def print_row(name: str, counts: PageCounts, elapsed: float) -> None:
            new = counts.created if titles_supplied else "-"
            updated = counts.updated if titles_supplied else "-"
            _stdout(
                f"{name:<22} {counts.pages:8} {new:>7} {updated:>7} {counts.blocked:8} {counts.failures:8} {elapsed:8.1f}s"
            )

        totals = PageCounts()
        for row in results:
            print_row(row.name, row.counts, row.elapsed)
            totals.add(row.counts)
        _stdout("-" * 79)
        print_row("TOTAL", totals, total_time)
        if bool(peak_mb):
            _stdout(f"Peak memory: {peak_mb:.1f} MB")
        else:
            _stdout("Peak memory: not available on this platform")
        for row in results:
            if row.counts.gaps:
                counts = row.counts
                _stdout(
                    f"{row.name}: {counts.local_drafts} local only, {counts.held} held, {counts.skipped} skipped"
                )
            if bool(row.not_run):
                _stdout(f"Not run: {row.name} ({row.not_run})")
        if game == _POE2 and any(row.name == "items" for row in results):
            _stdout("For PoE 2 gems use pypoe gem export --all --output-dir gems.")
        if not titles_supplied:
            _stdout("Created and updated are '-' because no --wiki-titles snapshot was supplied.")
