"""Check transcribed English unsocketed gem tooltips against a matching gem audit."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from PyPoE.tui.infobox import _gem_properties, _text
from tools.gem_parity import unpack


def compare_captures(audit, snapshot):
    if audit["build"] != snapshot["build"] or audit["language"] != snapshot["language"]:
        raise ValueError("Expected the same English build for audit and captures")
    if audit["language"] != "English" or snapshot["context"] != "unsocketed":
        raise ValueError("Only English unsocketed gem tooltips are comparable")
    if not snapshot["captures"]:
        raise ValueError("No captures supplied")
    records = defaultdict(list)
    for row in audit["records"]:
        if row["status"] in ("checked", "review"):
            records[row["id"], row["variant"]].append(row)
    for capture in snapshot["captures"]:
        source = capture["source"]
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Every capture needs a source")
        key = capture["id"], capture["variant"]
        rows = records[key]
        if len(rows) != 1:
            raise ValueError(f"Expected one record for {key}, found {len(rows)}")
        args = unpack(rows[0]["fields"])
        level = capture["level"]
        if type(level) is not int or level < 1:
            raise ValueError("Expected a positive gem level")
        properties = [f"{k}: {v}" for k, v in _gem_properties(args, level=level)]
        # Match the card's support-last order, preserving repeated names.
        sections = [k[:-5] for k in args if re.fullmatch(r"skill_section\d+_text", k)]
        sections.sort(key=lambda k: args.get(k + "_kind") == "support")
        local = {
            "tabs": [_text(args[k + "_name"]) for k in sections if args.get(k + "_name")],
            "properties": properties,
            "tags": [s.strip() for s in args.get("gem_tags", "").split(",") if s.strip()],
            "description": _text(args.get("gem_description", "")),
        }
        observed = capture["observed"]
        if not observed or not observed.keys() <= local.keys():
            raise ValueError(f"Expected one or more of {list(local)}")
        for field, expected in observed.items():
            if expected != local[field]:
                yield {
                    "source": source,
                    "id": key[0],
                    "variant": key[1],
                    "level": level,
                    "field": field,
                    "client": expected,
                    "local": local[field],
                }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    audit = json.loads(args.audit.read_text(encoding="utf-8"))
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    try:
        issues = list(compare_captures(audit, snapshot))
    except (ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps({"captures": len(snapshot["captures"]), "differences": issues}, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
