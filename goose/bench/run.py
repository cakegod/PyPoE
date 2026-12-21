"""Linux warm-cache CLI benchmark. Compare two builds, including startup."""

import argparse
import os
import statistics
import subprocess
import tempfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("root", type=Path, help="PoE 2 game root")
    parser.add_argument("--candidate", type=Path, default=Path(".cache/goose/pypoe"))
    parser.add_argument("--runs", type=int, default=6)
    parser.add_argument("--parquet", action="store_true")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("expected a positive run count")
    work = Path(".cache/goose/bench")
    work.mkdir(exist_ok=True, parents=True)
    os.environ["TMPDIR"] = str(work.resolve())
    timer = work / "measure"
    subprocess.run(["cc", "goose/bench/measure.c", "-o", timer], check=True)
    tables = "table export --quiet ItemClasses BaseItemTypes "
    cases = ["item find", "gem find", tables + "--compact"]
    if args.parquet:
        cases.append(tables + "--format parquet")
    for case in cases:
        samples: list[list[tuple[float, float]]] = [[], []]
        for trial in range(args.runs + 1):
            with tempfile.TemporaryDirectory(dir=work) as folder:
                paths = [Path(folder) / str(i) for i in range(2)]
                for i in [trial % 2, 1 - trial % 2]:
                    exe = [args.baseline, args.candidate][i]
                    cmd = [
                        timer,
                        exe.resolve(),
                        "--offline",
                        *case.split(),
                        "--data-dir",
                        args.root,
                    ]
                    if case.endswith("parquet"):
                        cmd.extend(["--output-dir", paths[i]])
                    result = subprocess.run(cmd, capture_output=True, check=True)
                    if not case.endswith("parquet"):
                        paths[i].write_bytes(result.stdout)
                    ms, rss = map(float, result.stderr.splitlines()[-1].split())
                    if trial:
                        samples[i].append((ms, rss / 1024))
                a, b = paths
                if case.endswith("parquet"):
                    import pyarrow.parquet as pq

                    for name in ["ItemClasses.parquet", "BaseItemTypes.parquet"]:
                        if not pq.read_table(a / name).equals(pq.read_table(b / name)):
                            raise ValueError(name)
                elif not a.stat().st_size or a.read_bytes() != b.read_bytes():
                    raise ValueError(case)
        print(case, flush=True)
        for exe, values in zip([args.baseline, args.candidate], samples, strict=True):
            times, memory = zip(*values, strict=True)
            print(
                f"{exe}: {statistics.median(times):.2f} ms, {statistics.median(memory):.2f} MiB",
                flush=True,
            )


if __name__ == "__main__":
    main()
