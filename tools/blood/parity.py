#!/usr/bin/env python3
"""Compare the Blood `pypoe` table export/find slice with the Python oracle.

Usage: python3 tools/blood/parity.py [BLOOD_BINARY]
The Blood binary is built with `tools/blood/blood build --release` from blood/.
Runs from the repository root; every case must be byte-identical or the script
exits 1.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".venv" / "bin" / "python"
BLOOD = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".cache" / "pypoe-blood"
DATA = "tests/fixtures/minimal_data"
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
    return subprocess.run(cmd, cwd=ROOT, capture_output=True)


def main() -> int:
    if not PYTHON.exists() or not BLOOD.exists():
        print("missing oracle or Blood binary", PYTHON, BLOOD, file=sys.stderr)
        return 2
    failures = 0
    for name, extra in CASES:
        py = run([str(PYTHON), "-m", "pypoe", *BASE, *extra])
        blood = run([str(BLOOD), *BASE, *extra])
        same = py.returncode == blood.returncode == 0 and py.stdout == blood.stdout and py.stderr == blood.stderr
        size = len(py.stdout)
        digest = hashlib.sha256(py.stdout).hexdigest()
        print(f"{name:28s} {size:7d} bytes  sha256={digest[:16]}  {'OK' if same else 'MISMATCH'}")
        if not same:
            failures += 1
            print("  python rc", py.returncode, "stderr", py.stderr[:200])
            print("  blood  rc", blood.returncode, "stderr", blood.stderr[:200])

    py_find = run([str(PYTHON), "-m", "pypoe", "table", "find", "itemclasses.dat", "--game", "1"])
    blood_find = run([str(BLOOD), "table", "find", "itemclasses.dat", "--game", "1"])
    find_ok = blood_find.returncode == 0 and blood_find.stdout == b"ItemClasses.dat\n"
    print(f"table find itemclasses.dat   stdout={blood_find.stdout!r}  {'OK' if find_ok else 'MISMATCH'}")
    if not find_ok:
        failures += 1
    if py_find.returncode != 0:
        print("  note: Python table find delegates to the native Goose binary; unavailable here")

    for args in [
        ["table", "find", "IndexableMonsterMods"],
        ["table", "find", "IndexableMonsterMods", "--patch", "0.5.5.10"],
        ["table", "find", "--game", "1", "--patch", "0.5.5.10"],
        ["table", "export", "--offline", "--quiet", "--game", "1", "--data-dir", "/missing", "ItemClasses.dat"],
        ["table", "export", "--offline", "--game", "1", "--data-dir", DATA],
    ]:
        r = run([str(BLOOD), *args])
        print(f"blood {' '.join(args):70s} rc={r.returncode} out={r.stdout[:60]!r} err={r.stderr[:80]!r}")
    print("RESULT", "PASS" if failures == 0 else f"FAIL ({failures})")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
