"""Benchmark three full PoE 2 wiki dry runs in one process.

Each run is ``poe2wiki --patch 0.5.5.10 all --wiki-dry-run``. The tool reports
pages, failures, page hash, wall seconds, CPU seconds from
``time.process_time()`` and peak RSS. CPU time is the comparison gate; wall
time is context because this machine is shared.

Usage::

    python tools/release/bench_wiki.py --patch 0.5.5.10

Use ``--runs N`` to change the run count (default 3). Exporter arguments go
before ``all``. Results are printed as ``BENCH`` lines and a final
``BENCH_MEDIAN``/``BENCH_MIN`` line.
"""

from __future__ import annotations

import io
import statistics
import sys
import threading
import time
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass

from PyPoE.cli import export
from PyPoE.wiki.poe2 import batch
from tools.release.page_hash import _make_renderer, hash_pages

# The three-run minimum at e2ea4c16. Reject a change above the 10% guard.
BASELINE_CPU = 156.187
CPU_LIMIT = BASELINE_CPU * 1.10


class _PeakRss:
    """Sample process RSS while one run is active."""

    def __init__(self) -> None:
        self.peak = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @staticmethod
    def _rss_mb() -> float:
        try:
            with open("/proc/self/statm", encoding="ascii") as handle:
                pages = int(handle.read().split()[1])
            return pages * 4096 / 1024.0 / 1024.0
        except OSError:
            return 0.0

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak = max(self.peak, self._rss_mb())
            self._stop.wait(0.05)

    def stop(self) -> float:
        self._stop.set()
        self._thread.join(timeout=2)
        return self.peak


@dataclass(frozen=True, slots=True)
class _Run:
    wall: float
    cpu: float
    rss_mb: float
    pages: int
    failures: int
    sha256: str
    bytes: int
    rc: int


def _run_once(args: list[str]) -> _Run:
    pages: list[tuple[str, str]] = []
    counts: list[batch.PageCounts] = []
    renderer = _make_renderer(pages)
    original = batch.AllCommandHandler._render_result

    def hook(handler, result, titles, fail_fast=False, **kwargs):
        page_counts = renderer(handler, result, titles, fail_fast)
        counts.append(page_counts)
        return page_counts

    rss = _PeakRss()
    type.__setattr__(batch.AllCommandHandler, "_render_result", hook)
    cpu_start = time.process_time()
    wall_start = time.perf_counter()
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rc = export.main(["poe2wiki", *args, "all", "--wiki-dry-run"])
    finally:
        wall = time.perf_counter() - wall_start
        cpu = time.process_time() - cpu_start
        peak = rss.stop()
        type.__setattr__(batch.AllCommandHandler, "_render_result", original)

    result = hash_pages(pages)
    return _Run(
        wall=wall,
        cpu=cpu,
        rss_mb=peak,
        pages=result.pages,
        failures=sum(count.failures for count in counts),
        sha256=result.sha256,
        bytes=result.byte_count,
        rc=rc,
    )


def _main(argv: list[str]) -> int:
    runs = 3
    if "--runs" in argv:
        index = argv.index("--runs")
        runs = int(argv[index + 1])
        del argv[index : index + 2]

    results: list[_Run] = []
    for number in range(1, runs + 1):
        result = _run_once(argv)
        results.append(result)
        print(
            "BENCH run=%d wall=%.3f cpu=%.3f rss_mb=%.1f pages=%d failures=%d "
            "bytes=%d sha256=%s rc=%d"
            % (
                number,
                result.wall,
                result.cpu,
                result.rss_mb,
                result.pages,
                result.failures,
                result.bytes,
                result.sha256,
                result.rc,
            ),
            flush=True,
        )

    cpus = [result.cpu for result in results]
    minimum = min(cpus)
    passed = minimum <= CPU_LIMIT
    print(
        "BENCH_MEDIAN cpu=%.3f min=%.3f runs=%d" % (statistics.median(cpus), minimum, len(cpus)),
        flush=True,
    )
    print(
        "BENCH_GUARD baseline=%.3f limit=%.3f passed=%s" % (BASELINE_CPU, CPU_LIMIT, passed),
        flush=True,
    )
    return 0 if passed and all(result.rc == 0 and result.failures == 0 for result in results) else 1


def main(argv=None) -> int:
    return _main(list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
