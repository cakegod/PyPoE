#!/usr/bin/env python3
"""Map every Goose test suite to its Blood test file.

Reads `// Goose suite: goose/...test.goose` headers under blood/ and compares
them with `goose/**/*.test.goose`.

Usage:
  python3 tools/blood/mapping.py            # print a markdown table
  python3 tools/blood/mapping.py --check    # exit 1 if any suite is unmapped
  python3 tools/blood/mapping.py --write docs/blood-test-mapping.md
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOOSE_PATTERN = "**/*.test.goose"
HEADER = re.compile(r"Goose suite:\s*(goose/[^\s]+\.test\.goose)")


def discover() -> tuple[list[str], dict[str, list[str]]]:
    suites = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "goose").glob(GOOSE_PATTERN))
    mapped: dict[str, list[str]] = {}
    for path in sorted((ROOT / "blood").rglob("*.blood")):
        text = path.read_text(errors="replace")
        for match in HEADER.finditer(text):
            mapped.setdefault(match.group(1), []).append(path.relative_to(ROOT).as_posix())
    return suites, mapped


def test_count(path: Path) -> int:
    text = path.read_text(errors="replace")
    return len(re.findall(r'(?m)^test "', text))


def make_table(suites: list[str], mapped: dict[str, list[str]]) -> str:
    out = [
        "| Goose test suite | Blood test file(s) | Blood tests | Status |",
        "|---|---|---:|---|",
    ]
    for suite in suites:
        files = mapped.get(suite, [])
        count = sum(test_count(ROOT / f) for f in files)
        status = "mapped" if files else "missing"
        names = "<br>".join(f"`{f}`" for f in files) if files else "—"
        out.append(f"| `{suite}` | {names} | {count} | {status} |")
    mapped_count = sum(1 for s in suites if s in mapped)
    out.append("")
    out.append(f"Suites: {len(suites)} total, {mapped_count} mapped, {len(suites) - mapped_count} missing.")
    extra = sorted(set(mapped) - set(suites))
    if extra:
        out.append("Headers that do not match a Goose suite: " + ", ".join(f"`{x}`" for x in extra))
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", metavar="PATH")
    args = parser.parse_args()
    suites, mapped = discover()
    table = make_table(suites, mapped)
    missing = [s for s in suites if s not in mapped]
    if args.write:
        target = ROOT / args.write
        target.write_text(table)
        print(f"wrote {target} ({len(suites) - len(missing)}/{len(suites)} mapped)")
    else:
        print(table, end="")
    if args.check and missing:
        print(f"missing {len(missing)} Goose suites", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
