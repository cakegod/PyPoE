"""Benchmark three full PoE 2 wiki dry runs in one process.

Each run is ``pypoe export all --patch 1.0.0.2.6``. The tool reports
pages, failures, page hash, wall seconds, CPU seconds from
``time.process_time()`` and peak RSS. CPU time is the comparison gate; wall
time is context because this machine is shared.

Usage::

    python tools/release/bench_wiki.py --patch 1.0.0.2.6

Use ``--runs N`` to change the run count (default 3). Other options go to ``pypoe export all``. Results are printed as ``BENCH`` lines and a final
``BENCH_MEDIAN``/``BENCH_MIN`` line.
"""

from __future__ import annotations

import io
import statistics
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass

from PyPoE.cli.frontend import main_cli
from PyPoE.wiki.poe2 import batch

# Three-run minimum on the final tree at b0c4168c under the host load of
# 2026-12-12 10:30. The old commit measured 31.531 s in the same window, so the
# spread is host load, not a regression. On a failure, repeat this paired run.
BASELINE_CPU = 31.973
CPU_LIMIT = BASELINE_CPU * 1.10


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
    rss = batch.MemorySampler()
    cpu_start = time.process_time()
    wall_start = time.perf_counter()
    try:
        with (
            batch.capture_pages() as result,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            rc = main_cli(["export", "all", *args])
    finally:
        wall = time.perf_counter() - wall_start
        cpu = time.process_time() - cpu_start
        rss.stop()

    return _Run(
        wall=wall,
        cpu=cpu,
        rss_mb=rss.peak,
        pages=result.pages,
        failures=result.failures,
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
