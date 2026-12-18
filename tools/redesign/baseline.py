"""Compare pinned offline CLI runs in disposable source trees. Run from repository root."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import statistics
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from tools.process import ProcessTimeoutError, check_output, run

if TYPE_CHECKING:
    from collections.abc import Iterator

_TIMEOUT_SECONDS = 120
_ERROR_TAIL = 500


class _Options(argparse.Namespace):
    refs: list[str]
    runs: int

    def __init__(self) -> None:
        super().__init__()
        self.refs = []
        self.runs = 3


@dataclass(frozen=True, slots=True)
class _Sample:
    sha256: list[str]
    median_ms: float
    samples_ms: list[int]


def cases() -> Iterator[list[str]]:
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


def measure(root: str, args: list[str], runs: int) -> _Sample:
    times: list[int] = []
    hashes: set[str] = set()
    for _ in range(runs):
        start = time.perf_counter()
        result = run(
            [sys.executable, "-B", "-E", "-m", "PyPoE", "--offline", "--quiet", *args],
            cwd=root,
            timeout=_TIMEOUT_SECONDS,
        )
        times.append(round((time.perf_counter() - start) * 1000))
        if result.returncode or not result.stdout:
            msg = f"{args}: {result.stderr.decode()[-_ERROR_TAIL:]}"
            raise RuntimeError(msg)
        hashes.add(hashlib.sha256(result.stdout).hexdigest())
    return _Sample(sorted(hashes), statistics.median(times), times)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    assert parser.add_argument("refs", nargs="+") is not None
    assert parser.add_argument("--runs", type=int, default=3) is not None
    options = _Options()
    assert parser.parse_args(argv, namespace=options) is not None
    if options.runs < 1:
        parser.error("runs must be positive")
    expected: dict[tuple[str, ...], list[str]] = {}
    failed = False
    for ref in options.refs:
        with tempfile.TemporaryDirectory() as directory:
            archive = check_output(["git", "archive", "--", ref, "PyPoE"])
            with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
                tree.extractall(directory, filter="data")
            for args in cases():
                command = args[: args.index("--data-dir")] if "--data-dir" in args else args
                payload: dict[str, object] = {"ref": ref, "command": command}
                try:
                    sample = measure(directory, args, options.runs)
                except (RuntimeError, ProcessTimeoutError) as exc:
                    failed = True
                    payload["error"] = str(exc)
                else:
                    if len(sample.sha256) != 1 or sample.sha256 != expected.setdefault(
                        tuple(args), sample.sha256
                    ):
                        failed = True
                    payload["sha256"] = sample.sha256
                    payload["median_ms"] = sample.median_ms
                    payload["samples_ms"] = sample.samples_ms
                print(json.dumps(payload), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
