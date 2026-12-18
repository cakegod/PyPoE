"""Check transcribed English unsocketed gem tooltips against a matching gem audit."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

import msgspec

from PyPoE.tui.infobox import gem_properties, text_value
from tools.gem_parity import unpack

if TYPE_CHECKING:
    from collections.abc import Iterator


class _AuditRow(TypedDict):
    status: str
    id: str
    variant: str
    fields: dict[str, str]


class _Audit(TypedDict):
    build: str
    language: str
    records: list[_AuditRow]


class _Capture(TypedDict):
    source: str
    id: str
    variant: str
    level: int
    observed: dict[str, list[str] | str]


class _Snapshot(TypedDict):
    build: str
    language: str
    context: str
    captures: list[_Capture]


class _Issue(TypedDict):
    source: str
    id: str
    variant: str
    level: int
    field: str
    client: list[str] | str
    local: list[str] | str


class _Options(argparse.Namespace):
    audit: Path
    snapshot: Path

    def __init__(self) -> None:
        super().__init__()
        self.audit = Path()
        self.snapshot = Path()


def _local_fields(args: dict[str, str], level: int) -> dict[str, list[str] | str]:
    properties = [f"{k}: {v}" for k, v in gem_properties(args, level=level)]
    # Match the card's support-last order, preserving repeated names.
    sections = [k[:-5] for k in args if re.fullmatch(r"skill_section\d+_text", k)]
    sections.sort(key=lambda k: args.get(k + "_kind") == "support")
    return {
        "tabs": [text_value(args[k + "_name"]) for k in sections if args.get(k + "_name")],
        "properties": properties,
        "tags": [s.strip() for s in args.get("gem_tags", "").split(",") if s.strip()],
        "description": text_value(args.get("gem_description", "")),
    }


def _capture_issues(
    capture: _Capture,
    audit_row: _AuditRow,
) -> Iterator[_Issue]:
    args = unpack(audit_row["fields"])
    if capture["level"] < 1:
        msg = "Expected a positive gem level"
        raise ValueError(msg)
    local = _local_fields(args, capture["level"])
    observed = capture["observed"]
    if not observed or not observed.keys() <= local.keys():
        msg = f"Expected one or more of {list(local)}"
        raise ValueError(msg)
    for field, expected in observed.items():
        if expected != local[field]:
            yield {
                "source": capture["source"],
                "id": capture["id"],
                "variant": capture["variant"],
                "level": capture["level"],
                "field": field,
                "client": expected,
                "local": local[field],
            }


def compare_captures(audit: _Audit, snapshot: _Snapshot) -> Iterator[_Issue]:
    if audit["build"] != snapshot["build"] or audit["language"] != snapshot["language"]:
        msg = "Expected the same English build for audit and captures"
        raise ValueError(msg)
    if audit["language"] != "English" or snapshot["context"] != "unsocketed":
        msg = "Only English unsocketed gem tooltips are comparable"
        raise ValueError(msg)
    if not snapshot["captures"]:
        msg = "No captures supplied"
        raise ValueError(msg)
    records: defaultdict[tuple[str, str], list[_AuditRow]] = defaultdict(list)
    for row in audit["records"]:
        if row["status"] in {"checked", "review"}:
            records[row["id"], row["variant"]].append(row)
    for capture in snapshot["captures"]:
        source = capture["source"]
        if not source.strip():
            msg = "Every capture needs a source"
            raise ValueError(msg)
        key = capture["id"], capture["variant"]
        rows = records[key]
        if len(rows) != 1:
            msg = f"Expected one record for {key}, found {len(rows)}"
            raise ValueError(msg)
        yield from _capture_issues(capture, rows[0])


def _load_options(
    argv: list[str] | None = None,
) -> tuple[argparse.ArgumentParser, _Options]:
    parser = argparse.ArgumentParser(description=__doc__)
    assert parser.add_argument("audit", type=Path) is not None
    assert parser.add_argument("snapshot", type=Path) is not None
    options = _Options()
    assert parser.parse_args(argv, namespace=options) is not None
    return parser, options


def main(argv: list[str] | None = None) -> int:
    parser, options = _load_options(argv)
    audit = msgspec.json.Decoder(_Audit).decode(options.audit.read_text(encoding="utf-8"))
    snapshot = msgspec.json.Decoder(_Snapshot).decode(options.snapshot.read_text(encoding="utf-8"))
    try:
        issues = list(compare_captures(audit, snapshot))
    except (ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps({"captures": len(snapshot["captures"]), "differences": issues}, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
