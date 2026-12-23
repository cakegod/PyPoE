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
    json_table: str | None = None
    game: int | None = None
    patch: str | None = None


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


def _cases(args: _Options, parser: argparse.ArgumentParser) -> list[str]:
    tables = "table export --quiet ItemClasses BaseItemTypes "
    cases = ["item find", "gem find", tables + "--compact"]
    if args.json_table is not None:
        if not args.json_table.isidentifier():
            parser.error("expected one table name")
        if args.patch is not None and not all(s.isdecimal() for s in args.patch.split(".")):
            parser.error("expected a dotted patch number")
        cmd = f"table export --quiet {args.json_table} --game {args.game or 2}"
        if args.patch:
            cmd += f" --patch {args.patch}"
        cases = [cmd, cmd + " --compact", cmd + " --objects"]
    elif args.game is not None or args.patch is not None:
        parser.error("--game and --patch require --json-table")
    if args.parquet:
        cases.append(tables + "--format parquet")
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("baseline", type=Path)
    _ = parser.add_argument("root", type=Path, help="Game root or loose DAT directory")
    _ = parser.add_argument("--candidate", type=Path)
    _ = parser.add_argument("--runs", type=int)
    mode = parser.add_mutually_exclusive_group()
    _ = mode.add_argument("--parquet", action="store_true")
    _ = mode.add_argument(
        "--json-table", help="Compare pretty, compact and object exports of TABLE"
    )
    _ = parser.add_argument("--game", type=int, choices=(1, 2))
    _ = parser.add_argument("--patch")
    args = parser.parse_args(namespace=_Options())
    if args.runs < 1:
        parser.error("expected a positive run count")
    cases = _cases(args, parser)
    _WORK.mkdir(exist_ok=True, parents=True)
    os.environ["TMPDIR"] = str(_WORK.resolve())
    _ = check_output(["cc", "goose/bench/measure.c", "-o", str(_TIMER)])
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
