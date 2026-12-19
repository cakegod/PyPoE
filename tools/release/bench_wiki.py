"""Time repeated PoE 2 exports and verify that the rendered pages match."""

from __future__ import annotations

import argparse
import io
import re
import statistics
import sys
import time
from contextlib import redirect_stdout
from dataclasses import dataclass

from pypoe.cli.frontend import main_cli
from pypoe.export import batch

# Compare on the same host and input before attributing a slowdown to code.
BASELINE_CPU = 31.973
CPU_LIMIT = BASELINE_CPU * 1.10
_DIGEST_RE = re.compile(r"[0-9a-fA-F]{64}")


@dataclass(frozen=True, slots=True)
class _Run:
    wall: float
    cpu: float
    rss_mb: float
    digest: batch.PageDigest
    rc: int


class _Options(argparse.Namespace):
    runs: int = 3
    expect_sha256: str | None = None


def _run_once(args: list[str]) -> _Run:
    rss = batch.MemorySampler()
    cpu_start = time.process_time()
    wall_start = time.perf_counter()
    try:
        # Keep errors visible even when the summary goes to the benchmark.
        with batch.capture_pages() as digest, redirect_stdout(io.StringIO()):
            rc = main_cli(["--quiet", "batch", "export", *args])
        wall = time.perf_counter() - wall_start
        cpu = time.process_time() - cpu_start
        return _Run(wall, cpu, rss.peak, digest, rc)
    finally:
        rss.stop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Other options go to pypoe batch export. Use --patch BUILD or --data-dir DIR.",
        allow_abbrev=False,
    )
    assert (
        parser.add_argument("--runs", type=int, default=3, help="Number of exports (default: 3)")
        is not None
    )
    assert (
        parser.add_argument(
            "--expect-sha256", metavar="HASH", help="Compare against a previous export"
        )
        is not None
    )
    options = _Options()
    _, args = parser.parse_known_args(argv, namespace=options)
    if options.runs < 1:
        parser.error("--runs must be at least 1")
    expected = options.expect_sha256
    if expected is not None and not _DIGEST_RE.fullmatch(expected):
        parser.error("--expect-sha256 needs a 64-digit hexadecimal page digest")

    cpus: list[float] = []
    walls: list[float] = []
    for number in range(1, options.runs + 1):
        run = _run_once(args)
        digest = run.digest
        print(
            f"BENCH run={number} wall={run.wall:.3f} cpu={run.cpu:.3f} rss_mb={run.rss_mb:.1f} pages={digest.pages} failures={digest.failures} bytes={digest.byte_count} sha256={digest.sha256} rc={run.rc}",
            flush=True,
        )
        if run.rc or digest.failures or not digest.pages:
            print("Export failed or returned no pages.", file=sys.stderr)
            return 1
        expected = expected or digest.sha256
        if digest.sha256 != expected.lower():
            print(f"Page digest changed. Expected {expected}.", file=sys.stderr)
            return 1
        cpus.append(run.cpu)
        walls.append(run.wall)

    median = statistics.median(cpus)
    passed = median <= CPU_LIMIT
    print(
        f"BENCH_MEDIAN cpu={median:.3f} min={min(cpus):.3f} runs={len(cpus)} wall={statistics.median(walls):.3f}"
    )
    print(f"BENCH_GUARD baseline={BASELINE_CPU:.3f} limit={CPU_LIMIT:.3f} passed={passed}")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
