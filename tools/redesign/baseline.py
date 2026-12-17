"""Compare pinned offline CLI runs in disposable source trees. Run from repository root."""

import argparse
import hashlib
import io
import json
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path


def cases():
    yield ["--version"]
    yield ["unique", "export", "Widowhail"]
    for game, parent, patch in [("1", "pypoe", "3.30.0.9.2"), ("2", "pypoe2", "1.0.0.4.3")]:
        root = Path(".cache", parent, patch).resolve(strict=True)
        data = ["--data-dir", str(root)]
        if game == "2":
            data += ["--patch", patch]
            yield ["gem", "export", "Ice Nova", *data]
        yield ["table", "export", "ItemClasses", "--game", game, *data]
        yield ["item", "export", "Crude Bow", "--game", game, *data]
        yield ["area", "export", "--rows", "0", "30", "--game", game, *data]


def measure(root, args, runs):
    times = []
    hashes = set()
    for _ in range(runs):
        start = time.perf_counter()
        result = subprocess.run(  # noqa: S603 - fixed CLI cases in a trusted checkout
            [sys.executable, "-B", "-E", "-m", "PyPoE", "--offline", "--quiet", *args],
            cwd=root,
            capture_output=True,
            timeout=120,
        )
        times.append(round((time.perf_counter() - start) * 1000))
        if result.returncode or not result.stdout:
            raise RuntimeError(f"{args}: {result.stderr.decode()[-500:]}")
        hashes.add(hashlib.sha256(result.stdout).hexdigest())
    return {"sha256": sorted(hashes), "median_ms": statistics.median(times), "samples_ms": times}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("refs", nargs="+")
    parser.add_argument("--runs", type=int, default=3)
    options = parser.parse_args()
    if options.runs < 1:
        parser.error("runs must be positive")
    expected = {}
    failed = False
    for ref in options.refs:
        with tempfile.TemporaryDirectory() as directory:
            archive = subprocess.check_output(["git", "archive", "--", ref, "PyPoE"])  # noqa: S603, S607 - trusted local Git revisions
            with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
                tree.extractall(directory, filter="data")
            for args in cases():
                try:
                    sample = measure(directory, args, options.runs)
                    hashes = sample["sha256"]
                    if len(hashes) != 1 or hashes != expected.setdefault(tuple(args), hashes):
                        failed = True
                except (RuntimeError, subprocess.TimeoutExpired) as exc:
                    failed = True
                    sample = {"error": str(exc)}
                print(
                    json.dumps(
                        dict(
                            ref=ref,
                            command=args[: args.index("--data-dir")]
                            if "--data-dir" in args
                            else args,
                            **sample,
                        )
                    ),
                    flush=True,
                )
    sys.exit(int(failed))
