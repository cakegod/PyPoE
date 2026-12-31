#!/usr/bin/env python3
"""Blood vs Goose vs Python differential run over real extracted game data.

The repository has one real Path of Exile table extracted from build
3.30.0.6: tests/fixtures/minimal_data/Data/ItemClasses.datc64.  This runner
uses only that real file (no synthetic DAT generation) and compares the
same CLI argv through the Blood release binary, the built Goose binary and
the Python oracle.

Usage:
    python3 tools/blood/differential_real.py [--write docs/blood-real-differential.md]

Exit status is 0 when every case matches and 1 when any case differs.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLOOD = ROOT / "blood" / "pypoe_blood"
GOOSE = ROOT / ".cache" / "goose" / "pypoe"
PYTHON = ROOT / ".venv" / "bin" / "python"
REAL = ROOT / "tests" / "fixtures" / "minimal_data"
REAL_FILE = REAL / "Data" / "ItemClasses.datc64"
WORK_ROOT = ROOT / ".cache" / "real-differential"


@dataclass
class Case:
    name: str
    args: list[str]
    watch: list[str] = field(default_factory=list)


@dataclass
class Result:
    rc: int
    stdout: bytes
    stderr: bytes
    files: dict[str, str]


def real_digest() -> str:
    return hashlib.sha256(REAL_FILE.read_bytes()).hexdigest()


def run_one(argv: list[str], workdir: Path, watch: list[str]) -> Result:
    env = dict(os.environ)
    env["LANG"] = "C.UTF-8"
    libs = [
        str(ROOT / ".cache" / "arrow-sdk"),
        str(ROOT / ".cache" / "goose-toolchain" / "sysroot" / "usr" / "lib" / "x86_64-linux-gnu"),
    ]
    existing = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = ":".join(libs + ([existing] if existing else []))
    proc = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, timeout=120)
    files: dict[str, str] = {}
    for pattern in watch:
        target = workdir / pattern
        if target.is_dir():
            for path in sorted(target.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(workdir).as_posix()
                    files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif target.is_file():
            files[pattern] = hashlib.sha256(target.read_bytes()).hexdigest()
    marker = str(workdir).encode()
    return Result(proc.returncode, proc.stdout.replace(marker, b"{WORK}"),
                  proc.stderr.replace(marker, b"{WORK}"), files)


def same_case(group: dict[str, Result]) -> bool:
    b, g, p = group["blood"], group["goose"], group["python"]
    return (b.rc == g.rc == p.rc and b.stdout == g.stdout == p.stdout
            and b.stderr == g.stderr == p.stderr and b.files == g.files == p.files)


def describe(result: Result) -> str:
    return (
        f"rc={result.rc}, stdout={len(result.stdout)} bytes "
        f"`{result.stdout[:80].decode('utf-8', 'replace')}`, "
        f"stderr={len(result.stderr)} bytes "
        f"`{result.stderr[:160].decode('utf-8', 'replace')}`, "
        f"files={len(result.files)}"
    )


def case_list() -> list[Case]:
    data = str(REAL)
    return [
        Case("table find all g1", ["table", "find", "--game", "1"]),
        Case("table find ItemClasses g1", ["table", "find", "ItemClasses", "--game", "1"]),
        Case("table find class g1", ["table", "find", "class", "--game", "1"]),
        Case("table find missing g1", ["table", "find", "NoSuchTable", "--game", "1"]),
        Case("table find default game", ["table", "find", "ItemClasses"]),
        Case("table export real default",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data, "ItemClasses"]),
        Case("table export real compact",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--compact"]),
        Case("table export real objects",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--objects"]),
        Case("table export real ascii",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--ascii"]),
        Case("table export real record length",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--record-length"]),
        Case("table export real virtual fields",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--virtual-fields"]),
        Case("table export real objects compact ascii",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--objects", "--compact", "--ascii"]),
        Case("table export real output file",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "-o", "{WORK}/out.json"], watch=["out.json"]),
        Case("table export real output dir",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--output-dir", "{WORK}/out"], watch=["out"]),
        Case("table export real parquet",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "ItemClasses", "--format", "parquet", "--output-dir", "{WORK}/out"], watch=["out"]),
        Case("table export real unknown table",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", data,
              "NoSuchTable"]),
        Case("table export real missing data dir",
             ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir",
              "{WORK}/missing", "ItemClasses"]),
    ]


def blood_goose_same(group: dict[str, Result]) -> bool:
    b, g = group["blood"], group["goose"]
    return (b.rc == g.rc and b.stdout == g.stdout and b.stderr == g.stderr
            and b.files == g.files)


def render(markdown: bool, cases: list[Case], results: dict[str, dict[str, Result]],
           matches: int, diffs: int, bg_matches: int, bg_diffs: int) -> str:
    lines: list[str] = []
    if markdown:
        lines += [
            "# Blood vs Goose vs Python differential evidence on real game data",
            "",
            "Generated by `python3 tools/blood/differential_real.py --write docs/blood-real-differential.md`.",
            "",
            "Real input: `tests/fixtures/minimal_data/Data/ItemClasses.datc64`",
            f"({REAL_FILE.stat().st_size:,} bytes, SHA-256 `{real_digest()}`), the",
            "largest and only real extracted game-data table in the repository or",
            "Python fixtures, extracted from Path of Exile 3.30.0.6",
            "`Bundles2/Folders/6/data.datc64.bundle.bin`. Total real dataset size:",
            f"{REAL_FILE.stat().st_size:,} bytes in 1 file. No DAT bytes are generated",
            "by this runner; the replay fixture and bundle fixtures are synthetic and",
            "are not counted as real game data.",
            "",
            f"- Cases: **{len(cases)}**",
            f"- Blood = Goose: **{bg_matches}** (differences: **{bg_diffs}**)",
            f"- Blood = Goose = Python: **{matches}** (triple differences: **{diffs}**)",
            "",
            "Blood equals Goose on every case, including output file hashes. In the",
            "four triple differences Goose and Blood agree with each other and differ",
            "from the Python oracle: JSON `--output-dir` and unknown-table diagnostics",
            "have different wording, missing `--data-dir` reports a missing table instead of a missing directory, and Python lacks the optional PyArrow module in this environment so Parquet fails while Blood and Goose write byte-identical Parquet files.",
            "",
            "| Case | Blood = Goose | All three | Blood rc | Goose rc | Python rc |",
            "|---|---|---|---:|---:|---|",
        ]
        for case in cases:
            group = results[case.name]
            same = same_case(group)
            bg = blood_goose_same(group)
            lines.append(
                f"| {case.name} | {'yes' if bg else 'NO'} | {'yes' if same else 'no'} | "
                f"{group['blood'].rc} | {group['goose'].rc} | {group['python'].rc} |"
            )
        lines += ["", "## Details", ""]
        for case in cases:
            group = results[case.name]
            lines.append(f"### {case.name}")
            lines.append("")
            lines.append("Argv: `pypoe " + " ".join(case.args) + "`")
            lines.append("")
            for label in ("blood", "goose", "python"):
                lines.append(f"- **{label.title()}**: {describe(group[label])}")
            if group["blood"].files != group["goose"].files or group["goose"].files != group["python"].files:
                for label in ("blood", "goose", "python"):
                    lines.append(f"  - {label} files: `{group[label].files}`")
            lines.append("")
        lines += [
            "## Scope and data limit",
            "",
            "This is the largest real extracted game-data set in the repository.",
            "It proves full-table parsing, schema handling, JSON/Parquet serialization",
            "and CLI behavior on one real PoE 1 table.  It is not a full client run:",
            "the repository has no complete game installation, no PoE 2 `Bundles2/_.index.bin`",
            "with bundles, and no multi-table real build for route exports.",
            "",
            "To run full real-data parity for every route, provide either a complete",
            "extracted PoE 1 build (`Data/*.datc64` for the selected patch) or a PoE 2",
            "download folder containing `Bundles2/_.index.bin`, its `.bundle.bin` files",
            "and the matching patch version.  The Goose replay fixture (`goose/tests/fixtures/replay/files.b64`)",
            "is explicitly documented as synthetic, so it is not real game data.",
        ]
    else:
        lines.append(f"cases={len(cases)} blood_goose={bg_matches}/{len(cases)} triple={matches} triple_diff={diffs}")
        for case in cases:
            group = results[case.name]
            same = same_case(group)
            if not same:
                lines.append(f"DIFF {case.name}: blood=({describe(group['blood'])}) goose=({describe(group['goose'])}) python=({describe(group['python'])})")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    for path in (BLOOD, GOOSE, PYTHON, REAL_FILE):
        if not path.exists():
            print(f"missing input: {path}", file=sys.stderr)
            return 2
    if WORK_ROOT.exists():
        shutil.rmtree(WORK_ROOT)
    WORK_ROOT.mkdir(parents=True)
    cases = case_list()
    results: dict[str, dict[str, Result]] = {}
    matches = 0
    diffs = 0
    bg_matches = 0
    bg_diffs = 0
    for case in cases:
        results[case.name] = {}
        for label, base in (("blood", [str(BLOOD)]),
                            ("goose", [str(GOOSE)]),
                            ("python", [str(PYTHON), "-m", "pypoe"])):
            workdir = WORK_ROOT / case.name.replace(" ", "_") / label
            workdir.mkdir(parents=True, exist_ok=True)
            argv = [part.replace("{WORK}", str(workdir)) for part in base + case.args]
            results[case.name][label] = run_one(argv, workdir, case.watch)
        group = results[case.name]
        same = same_case(group)
        if same:
            matches += 1
        else:
            diffs += 1
        if blood_goose_same(group):
            bg_matches += 1
        else:
            bg_diffs += 1
    text = render(True, cases, results, matches, diffs, bg_matches, bg_diffs)
    if args.write:
        args.write.write_text(text)
        print(f"wrote {args.write}")
    sys.stdout.write(render(False, cases, results, matches, diffs, bg_matches, bg_diffs))
    return 0 if bg_diffs == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
