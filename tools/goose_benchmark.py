"""Linux warm-cache CLI benchmark. Compare two native builds, including startup."""

import argparse
import os
import statistics
import tempfile
from pathlib import Path

from tools.process import check_output, run

_WORK = Path(".cache/goose/bench")
_TIMER = _WORK / "measure"


class _Options(argparse.Namespace):
    baseline: Path = Path()
    root: Path = Path()
    candidate: Path = Path(".cache/goose/pypoe")
    runs: int = 6
    parquet: bool = False


def _measure(exe: Path, root: Path, case: str, dest: Path) -> tuple[float, float]:
    cmd = [str(_TIMER), str(exe.resolve()), "--offline", *case.split(), "--data-dir", str(root)]
    parquet = case.endswith("parquet")
    if parquet:
        cmd.extend(["--output-dir", str(dest)])
    result = run(cmd)
    if result.returncode:
        raise SystemExit(f"{exe} {case}: {result.stderr.decode(errors='replace')}")
    if not parquet:
        _ = dest.write_bytes(result.stdout)
    ms, rss = map(float, result.stderr.splitlines()[-1].split())
    return ms, rss / 1024


def _verify(case: str, a: Path, b: Path) -> None:
    if case.endswith("parquet"):
        import pyarrow.parquet as pq

        for name in ["ItemClasses.parquet", "BaseItemTypes.parquet"]:
            if not pq.read_table(a / name).equals(pq.read_table(b / name)):
                raise ValueError(name)
    elif not a.stat().st_size or a.read_bytes() != b.read_bytes():
        raise ValueError(case)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("baseline", type=Path)
    _ = parser.add_argument("root", type=Path, help="PoE 2 game root")
    _ = parser.add_argument("--candidate", type=Path)
    _ = parser.add_argument("--runs", type=int)
    _ = parser.add_argument("--parquet", action="store_true")
    args = parser.parse_args(namespace=_Options())
    if args.runs < 1:
        parser.error("expected a positive run count")
    _WORK.mkdir(exist_ok=True, parents=True)
    os.environ["TMPDIR"] = str(_WORK.resolve())
    _ = check_output(["cc", "goose/bench/measure.c", "-o", str(_TIMER)])
    tables = "table export --quiet ItemClasses BaseItemTypes "
    cases = ["item find", "gem find", tables + "--compact"]
    if args.parquet:
        cases.append(tables + "--format parquet")
    builds = (args.baseline, args.candidate)
    for case in cases:
        samples: list[list[tuple[float, float]]] = [[], []]
        for trial in range(args.runs + 1):
            with tempfile.TemporaryDirectory(dir=_WORK) as folder:
                paths = [Path(folder) / str(i) for i in range(2)]
                for i in [trial % 2, 1 - trial % 2]:
                    sample = _measure(builds[i], args.root, case, paths[i])
                    if trial:
                        samples[i].append(sample)
                _verify(case, paths[0], paths[1])
        print(case, flush=True)
        for exe, values in zip(builds, samples, strict=True):
            times, memory = zip(*values, strict=True)
            print(
                f"{exe}: {statistics.median(times):.2f} ms, {statistics.median(memory):.2f} MiB",
                flush=True,
            )


if __name__ == "__main__":
    main()
