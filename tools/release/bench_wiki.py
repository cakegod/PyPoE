"""Measure full native exports to disk and verify their ordered page-stream hashes."""

import argparse
import os
import re
import statistics
import subprocess  # ruff: ignore[suspicious-subprocess-import] - local native exporter only
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from tools.release.page_hash import PageHash, batch_output, read_output

_DIGEST_RE = re.compile(r"[0-9a-fA-F]{64}")


@dataclass(frozen=True, slots=True)
class Run:
    wall: float
    cpu: float
    rss_mb: float
    digest: PageHash


def _run_once(args: list[str]) -> Run:
    if not hasattr(os, "wait4"):
        raise RuntimeError("The native CPU/RSS benchmark requires POSIX wait4.")
    program = (
        os.environ.get("PYPOE_NATIVE") or Path(__file__).resolve().parents[2] / ".cache/goose/pypoe"
    )
    with batch_output(args) as (directory, options, _):
        # Wait on this run, not the Python host or an all-time high across runs.
        # wait4 includes resource use of children waited on by the native CLI.
        start = time.perf_counter()
        with subprocess.Popen(
            [program, "batch", "export", *options], stdout=subprocess.DEVNULL
        ) as child:
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        wall = time.perf_counter() - start
        if child.returncode:
            raise RuntimeError(f"Native batch exited {child.returncode}.")
        # Verification and scratch cleanup are intentionally outside the timing.
        digest, _rows = read_output(directory)
        rss = usage.ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)
        return Run(wall, usage.ru_utime + usage.ru_stime, rss, digest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Other options go to pypoe batch export. Supply --patch BUILD or --data-dir DIR.",
        allow_abbrev=False,
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--expect-sha256", metavar="HASH")
    parser.add_argument(
        "--max-cpu", type=float, help="Median CPU limit for a comparable on-disk workload"
    )
    options, args = parser.parse_known_args(argv)
    if options.runs < 1:
        parser.error("--runs must be at least 1")
    if options.max_cpu is not None and not 0 < options.max_cpu < float("inf"):
        parser.error("--max-cpu must be positive and finite")
    if options.runs > 1 and any(a == "--output-dir" or a.startswith("--output-dir=") for a in args):
        parser.error(
            "Use --runs 1 with an explicit --output-dir; repeats use fresh scratch directories."
        )
    expected = options.expect_sha256
    if expected is not None and not _DIGEST_RE.fullmatch(expected):
        parser.error("--expect-sha256 needs a 64-digit hexadecimal page digest")

    cpus: list[float] = []
    walls: list[float] = []
    for number in range(1, options.runs + 1):
        try:
            run = _run_once(args)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            print(f"Export failed: {exc}", file=sys.stderr)
            return 1
        digest = run.digest
        if not digest.pages:
            print("Export returned no pages.", file=sys.stderr)
            return 1
        print(
            f"BENCH run={number} wall={run.wall:.3f} cpu={run.cpu:.3f} rss_mb={run.rss_mb:.1f} "
            f"pages={digest.pages} bytes={digest.byte_count} sha256={digest.sha256}",
            flush=True,
        )
        expected = expected or digest.sha256
        if digest.sha256 != expected.lower():
            print(f"Page digest changed. Expected {expected}.", file=sys.stderr)
            return 1
        cpus.append(run.cpu)
        walls.append(run.wall)
    median = statistics.median(cpus)
    print(
        f"BENCH_MEDIAN mode=native-on-disk cpu={median:.3f} min={min(cpus):.3f} runs={len(cpus)} wall={statistics.median(walls):.3f}"
    )
    if options.max_cpu is None:
        return 0
    passed = median <= options.max_cpu
    print(f"BENCH_GUARD limit={options.max_cpu:.3f} passed={passed}")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
