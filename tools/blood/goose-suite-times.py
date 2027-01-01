#!/usr/bin/env python3
"""Run every Goose test suite separately with a per-suite timeout and record times.

Writes .cache/benchmark/goose_suites.json and prints a summary table.
"""
from __future__ import annotations
import argparse, concurrent.futures, json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blood"))
import benchmark as bench

def run_one(path: str, timeout: float, env: dict[str, str]) -> dict[str, object]:
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            ["bash", "tools/goose-test", "run", path, "--native", "--allow-skipped",
             "--timeout", str(max(1, int(timeout)))],
            cwd=ROOT, env=env, capture_output=True, timeout=timeout + 8,
        )
        elapsed = time.perf_counter() - start
        out = (proc.stdout + proc.stderr).decode("utf-8", "replace")
        tail = "\n".join([l for l in out.splitlines() if l.strip()][-2:])
        return {"suite": path, "seconds": round(elapsed, 2), "rc": proc.returncode,
                "status": "passed" if proc.returncode == 0 else "failed", "tail": tail[:300]}
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - start
        return {"suite": path, "seconds": round(elapsed, 2), "rc": 124,
                "status": "timeout", "tail": "killed after per-suite timeout"}

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", default=".cache/benchmark/goose_suites.json")
    args = ap.parse_args()
    env = bench.systems_env()
    suites = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "goose").rglob("*.test.goose"))
    results: list[dict[str, object]] = []
    wall_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futs = [ex.submit(run_one, s, args.timeout, env) for s in suites]
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result(); results.append(r)
            print(f"{r['status']:7} {r['seconds']:6.2f}s {r['suite']}", flush=True)
    results.sort(key=lambda r: str(r["suite"]))
    wall_seconds = round(time.perf_counter() - wall_start, 2)
    out = {"timeout_seconds": args.timeout, "suites": len(suites), "elapsed_seconds": wall_seconds, "results": results}
    p = ROOT / args.out; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2))
    counts = {}
    for r in results: counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("SUMMARY", json.dumps(counts), f"wall_time={wall_seconds:.1f}s", f"sum_suite_time={sum(float(r['seconds']) for r in results):.1f}s")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
