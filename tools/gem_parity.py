"""Compare a local `gem check` audit to an offline English tooltip snapshot.

This is a one-way check for missing reference content. It deliberately does not
penalize extra client information or use website content to populate exports.
"""

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from PyPoE.tui.infobox import _gem_properties, _text
from PyPoE.wiki.poe2.gems.infobox import HEADERS


def normalize(text: str) -> str:
    text = text.casefold().replace("—", "-").replace("–", "-").replace("’", "'")  # noqa: RUF001 - punctuation in the reference
    text = text.replace("critical strike chance", "critical hit chance").replace(
        "modifers", "modifiers"
    )
    text = re.sub(r"<span [^>]*>([as])</span>", lambda m: {"s": "spell", "a": "attack"}[m[1]], text)
    text = re.sub(r"<<support_context_(attack|spell)>>", r"\1", text)
    text = re.sub(r"\b(?:sec|seconds?)\b", "s", text)
    text = re.sub(r"(?<=[\d)]) +s\b", "s", text)
    text = re.sub(r"(?<=\w)\((attack|spell)\)", r" (\1)", text)
    if text.startswith("cost:"):
        text = text.replace(", ", " ")
    if text.startswith("cooldown time:"):
        text = text.replace(" times)", " uses)")
    if text in (
        "this skill will copy the level of the gem it is socketed in",
        "will scale effect with the level of the gem it is socketed into",
    ):
        return "copies-gem-level"
    text = re.sub(r"\d+\.\d+", lambda m: m[0].rstrip("0").rstrip("."), text)
    text = re.sub(r"\((\d+(?:\.\d+)?)-\1\)", r"\1", text)
    text = re.sub(r"-\(0-(\d+(?:\.\d+)?)\)", r"(-\1-0)", text)
    return re.sub(r"\s+", " ", text).strip().rstrip(".")


def unpack(fields: dict[str, str]) -> dict[str, str]:
    """Restore the format-3 tables used by the TUI from flattened audit addresses."""
    args = {k: v for k, v in fields.items() if "[" not in k}
    tables = defaultdict(list)
    count = 0
    for k, v in fields.items():
        if m := re.fullmatch(r"gem_static\[(.+)\]", k):
            tables["gem_static"].append(f"{m[1]}; {v}")
        elif m := re.fullmatch(r"gem_levels\[(\d+)\]\.(.+)", k):
            tables["gem_levels"].append(f"{m[1]}; {m[2]}; {v}")
        elif re.fullmatch(r"gem_levels\[\d+\]", k):
            count += 1
    if count:
        args["gem_level_count"] = str(count)
    for key, rows in tables.items():
        args[key] = "\n".join([HEADERS[key], *rows])
    return args


def lines_in(pool):
    """One localized line can wrap across several tooltip rows."""
    return {
        normalize(" ".join(pool[i : i + n]))
        for i in range(len(pool))
        for n in range(1, min(3, len(pool) - i) + 1)
    }


def differences(fields, reference):
    args = unpack(fields)
    properties = [f"{k}: {v}" for k, v in _gem_properties(args)]
    sections = defaultdict(list)
    labels = []
    name = ""
    for k, v in args.items():
        if re.fullmatch(r"skill_section\d+_text", k):
            if k[:-4] + "name" in args:
                name = _text(args[k[:-4] + "name"])
                labels.append(name)
            sections[normalize(name)].extend(_text(v).splitlines())
    quality = _text(args.get("quality_type1_stat_text", "")).splitlines()
    by_tab = {name: lines_in(lines) for name, lines in sections.items()}
    tags = list(reference["tags"])
    section = ""
    tabs = []
    for kind, line in reference["parts"]:
        if kind == "hybridHeader":
            tabs.append(line)
            section = line
            continue
        if kind == "property" and ":" not in line and not line.startswith("This Skill"):
            tags.extend(line.split(","))
            continue
        if kind == "corrupted":
            continue
        pool = sections.get(normalize(section), [])
        if kind in ("qualityMod", "secondaryQualityMod"):
            pool = quality
        elif kind in ("property", "requirements") and ":" in line:
            pool = properties
        elif kind == "secDescrText" and not section:
            pool = [_text(args.get("gem_description", ""))]
        expected = normalize(line)
        if expected in lines_in(pool):
            continue
        if kind in ("explicitMod", "hybridProperty", "secDescrText"):
            other = [tab or "(main)" for tab, lines in by_tab.items() if expected in lines]
            if other:
                yield "other tab", section, line, " | ".join(other)
                continue
        if section == "Hidden" or "[DNT" in line:
            yield "internal reference", section, line, ""
            continue
        similar = [
            item
            for item in pool
            if normalize(item.partition(":")[0]) == normalize(line.partition(":")[0])
            or re.sub("[^a-z]", "", item.lower()) == re.sub("[^a-z]", "", line.lower())
        ]
        yield kind, section, line, " | ".join(similar)
    local_tags = args.get("gem_tags", "").split(",")
    if {normalize(t) for t in tags if t.strip()} != {normalize(t) for t in local_tags if t.strip()}:
        yield "tags", "", ", ".join(tags), args.get("gem_tags", "")
    if list(map(normalize, tabs)) != list(map(normalize, labels)):
        visible = [normalize(t) for t in tabs if t != "Hidden"]
        reason = "internal reference" if visible == list(map(normalize, labels)) else "tabs"
        yield reason, "", " | ".join(tabs), " | ".join(labels)


def compare(audit, refs):
    if audit["language"] != "English":
        raise ValueError("Expected an English audit")
    catalog = defaultdict(list)
    for ref in refs.values():
        options = catalog[normalize(ref["title"])]
        if not any(o["tags"] == ref["tags"] and o["parts"] == ref["parts"] for o in options):
            options.append(ref)
    records = [
        r for r in audit["records"] if r["status"] != "internal" and r["fields"].get("skill_id")
    ]
    counts = Counter(normalize(r["name"]) for r in records)
    for row in records:
        name = normalize(row["name"])
        options = catalog[name]
        if not options or len(options) != 1 or counts[name] != 1:
            yield row, "ambiguous" if options else "unmatched", []
        else:
            yield row, "matched", list(differences(row["fields"], options[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit = json.loads(args.audit.read_text(encoding="utf-8"))
    refs = json.loads(args.references.read_text(encoding="utf-8"))
    coverage = Counter()
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(
            ["name", "variant", "status", "field", "section", "reference", "local candidates"]
        )
        for row, status, issues in compare(audit, refs):
            coverage[status] += 1
            if issues:
                coverage["flagged"] += 1
            for issue in issues or [("", "", "", "")]:
                writer.writerow([row["name"], row["variant"], status, *issue])
    print(audit["build"], dict(coverage))


if __name__ == "__main__":
    main()
