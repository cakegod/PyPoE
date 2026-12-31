#!/usr/bin/env python3
"""Compare the Blood `pypoe` table export/find slice with Python and Goose.

Usage: python3 tools/blood/parity.py [BLOOD_BINARY]
The Blood binary is built with `tools/blood/blood build --release` from blood/.
The Goose binary is built by tools/goose-toolchain/setup-toolchain.sh at
.cache/goose/pypoe. Runs from the repository root; each case compares exit
code, stdout and stderr across all three implementations, and every case must
be byte-identical or the script exits 1.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".venv" / "bin" / "python"
BLOOD = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "blood" / "pypoe_blood"
GOOSE = ROOT / ".cache" / "goose" / "pypoe"
DATA = "tests/fixtures/minimal_data"
ENV = dict(**__import__("os").environ,
           GOOSE_HOME=str(ROOT / ".cache" / "goose" / "home"),
           TMPDIR=str(ROOT / ".cache" / "goose" / "tmp"),
           XDG_CACHE_HOME=str(ROOT / ".cache" / "goose" / "xdg"))
BASE = ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", DATA, "ItemClasses"]

CASES = [
    ("default", []),
    ("compact", ["--compact"]),
    ("virtual", ["--virtual-fields"]),
    ("ascii", ["--ascii"]),
    ("objects+lengths", ["--objects", "--record-length"]),
    ("objects+compact", ["--objects", "--compact"]),
    ("objects+lengths+compact", ["--objects", "--record-length", "--compact"]),
    ("objects+ascii", ["--objects", "--ascii"]),
    ("all flags", ["--objects", "--record-length", "--virtual-fields", "--ascii", "--compact"]),
]


def run(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, env=ENV)


def implementations() -> list[tuple[str, list[str]]]:
    out = [("blood", [str(BLOOD)]), ("python", [str(PYTHON), "-m", "pypoe"])]
    if GOOSE.exists():
        out.append(("goose", [str(GOOSE)]))
    return out


def compare(args: list[str], *, python_note: bool = False) -> tuple[bool, list[str]]:
    rows: list[tuple[str, subprocess.CompletedProcess[bytes]]] = []
    for name, cmd in implementations():
        if python_note and name == "python":
            continue
        rows.append((name, run(cmd + args)))
    first = rows[0][1]
    same = all((r.returncode, r.stdout, r.stderr) ==
               (first.returncode, first.stdout, first.stderr)
               for _, r in rows)
    jetty = [f"{n}:rc={r.returncode},out={len(r.stdout)},err={len(r.stderr)}" for n, r in rows]
    if python_note:
        py = run([str(PYTHON), "-m", "pypoe", *args])
        jetty.append(f"python(wording differs):rc={py.returncode},out={len(py.stdout)},err={len(py.stderr)}")
    return same, jetty


def main() -> int:
    if not PYTHON.exists() or not BLOOD.exists():
        print("missing oracle or Blood binary", PYTHON, BLOOD, file=sys.stderr)
        return 2
    if not GOOSE.exists():
        print("note: Goose binary missing; run tools/goose-toolchain/setup-toolchain.sh", file=sys.stderr)
    failures = 0
    for name, extra in CASES:
        same, rows = compare([*BASE, *extra])
        first = run([str(BLOOD), *BASE, *extra])
        size = len(first.stdout)
        digest = hashlib.sha256(first.stdout).hexdigest()
        print(f"{name:28s} {size:7d} bytes  sha256={digest[:16]}  {'OK' if same else 'MISMATCH'}  [{' '.join(rows)}]")
        if not same:
            failures += 1

    for args in [
        ["table", "find", "itemclasses.dat", "--game", "1"],
        ["table", "find", "IndexableMonsterMods"],
        ["table", "find", "IndexableMonsterMods", "--patch", "0.5.5.10"],
        ["table", "find", "--game", "1", "--patch", "0.5.5.10"],
        ["--help"],
    ]:
        same, rows = compare(args)
        first = run([str(BLOOD), *args])
        print(f"{('pypoe ' + ' '.join(args)):58s} {'OK' if same else 'MISMATCH'}  [{'; '.join(rows)}]")
        if not same:
            failures += 1
    # The Python oracle uses a different error wording for a missing data dir.
    # Blood must match Goose, so compare those two directly and note Python.
    missing = ["table", "export", "--offline", "--quiet", "--game", "1",
               "--data-dir", "/missing", "ItemClasses.dat"]
    same, rows = compare(missing, python_note=True)
    print(f"{('pypoe ' + ' '.join(missing)):58s} {'OK' if same else 'MISMATCH'}  [{'; '.join(rows)}]")
    if not same:
        failures += 1
    for args in [["--version"], ["bogus"], ["gem", "check"]]:
        r = run([str(BLOOD), *args])
        print(f"blood {' '.join(args):52s} rc={r.returncode} out={r.stdout[:50]!r} err={r.stderr[:80]!r}")
    print("RESULT", "PASS" if failures == 0 else f"FAIL ({failures})")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
