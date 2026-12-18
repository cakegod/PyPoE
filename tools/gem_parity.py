"""Compare a local `gem check` audit to an offline English tooltip snapshot.

This is a one-way check for missing reference content. It deliberately does not
penalize extra client information or use website content to populate exports.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypeAlias, TypedDict

import msgspec

from PyPoE.tui.infobox import gem_properties, text_value
from PyPoE.wiki.poe2.gems.infobox import HEADERS

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

_SIZE_LIMIT = 3
_EXPLICIT_KINDS = {"explicitMod", "hybridProperty", "secDescrText"}
_QUALITY_KINDS = {"qualityMod", "secondaryQualityMod"}


class _Record(TypedDict):
    status: str
    fields: dict[str, str]
    name: str
    variant: NotRequired[str]


class _Audit(TypedDict):
    language: str
    records: list[_Record]
    build: NotRequired[str]


class _Reference(TypedDict):
    tags: list[str]
    parts: list[tuple[str, str]]
    title: NotRequired[str]


class _Options(argparse.Namespace):
    audit: Path
    references: Path
    output: Path

    def __init__(self) -> None:
        super().__init__()
        self.audit = Path()
        self.references = Path()
        self.output = Path()


_Difference: TypeAlias = tuple[str, str, str, str]


def normalize(text: str) -> str:
    text = text.casefold().replace("\u2014", "-").replace("\u2013", "-").replace("\u2019", "'")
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
    if text in {
        "this skill will copy the level of the gem it is socketed in",
        "will scale effect with the level of the gem it is socketed into",
    }:
        return "copies-gem-level"
    text = re.sub(r"\d+\.\d+", lambda m: m[0].rstrip("0").rstrip("."), text)
    text = re.sub(r"\((\d+(?:\.\d+)?)-\1\)", r"\1", text)
    text = re.sub(r"-\(0-(\d+(?:\.\d+)?)\)", r"(-\1-0)", text)
    return re.sub(r"\s+", " ", text).strip().rstrip(".")


def unpack(fields: dict[str, str]) -> dict[str, str]:
    """Restore the format-3 tables used by the TUI from flattened audit addresses.

    Returns:
        The unpacked field mapping.
    """
    args = {k: v for k, v in fields.items() if "[" not in k}
    tables: defaultdict[str, list[str]] = defaultdict(list)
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


def lines_in(pool: Sequence[str]) -> set[str]:
    """One localized line can wrap across several tooltip rows.

    Returns:
        Normalized candidate lines formed from at most three rows.
    """
    return {
        normalize(" ".join(pool[i : i + n]))
        for i in range(len(pool))
        for n in range(1, min(_SIZE_LIMIT, len(pool) - i) + 1)
    }


def _sections(
    args: dict[str, str],
) -> tuple[dict[str, list[str]], list[str], list[str]]:
    sections: defaultdict[str, list[str]] = defaultdict(list)
    labels: list[str] = []
    name = ""
    for k, v in args.items():
        if re.fullmatch(r"skill_section\d+_text", k):
            if k[:-4] + "name" in args:
                name = text_value(args[k[:-4] + "name"])
                labels.append(name)
            sections[normalize(name)].extend(text_value(v).splitlines())
    quality = text_value(args.get("quality_type1_stat_text", "")).splitlines()
    return sections, labels, quality


@dataclass(frozen=True, slots=True)
class _Context:
    args: dict[str, str]
    sections: Mapping[str, list[str]]
    labels: list[str]
    quality: list[str]
    properties: list[str]


def _pool_for(kind: str, line: str, section: str, context: _Context) -> list[str]:
    pool = context.sections.get(normalize(section), [])
    if kind in _QUALITY_KINDS:
        return context.quality
    if kind in {"property", "requirements"} and ":" in line:
        return context.properties
    if kind == "secDescrText" and not section:
        return [text_value(context.args.get("gem_description", ""))]
    return list(pool)


def _similar_items(pool: Sequence[str], line: str) -> list[str]:
    return [
        item
        for item in pool
        if normalize(item.partition(":")[0]) == normalize(line.partition(":")[0])
        or re.sub(r"[^a-z]", "", item.lower()) == re.sub(r"[^a-z]", "", line.lower())
    ]


def _line_difference(
    kind: str,
    line: str,
    section: str,
    context: _Context,
    by_tab: Mapping[str, set[str]],
) -> _Difference | None:
    pool = _pool_for(kind, line, section, context)
    expected = normalize(line)
    if expected in lines_in(pool):
        return None
    if kind in _EXPLICIT_KINDS:
        other = [tab or "(main)" for tab, lines in by_tab.items() if expected in lines]
        if other:
            return "other tab", section, line, " | ".join(other)
    if section == "Hidden" or "[DNT" in line:
        return "internal reference", section, line, ""
    return kind, section, line, " | ".join(_similar_items(pool, line))


def _tags_difference(tags: Sequence[str], args: dict[str, str]) -> _Difference | None:
    local_tags = args.get("gem_tags", "").split(",")
    if {normalize(t) for t in tags if t.strip()} != {normalize(t) for t in local_tags if t.strip()}:
        return "tags", "", ", ".join(tags), args.get("gem_tags", "")
    return None


def _tabs_difference(tabs: Sequence[str], labels: Sequence[str]) -> _Difference | None:
    if list(map(normalize, tabs)) == list(map(normalize, labels)):
        return None
    visible = [normalize(t) for t in tabs if t != "Hidden"]
    reason = "internal reference" if visible == list(map(normalize, labels)) else "tabs"
    return reason, "", " | ".join(tabs), " | ".join(labels)


def _reference_differences(reference: _Reference, context: _Context) -> Iterator[_Difference]:
    by_tab = {name: lines_in(lines) for name, lines in context.sections.items()}
    tags = list(reference["tags"])
    section = ""
    tabs: list[str] = []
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
        difference = _line_difference(kind, line, section, context, by_tab)
        if difference is not None:
            yield difference
    tags_difference = _tags_difference(tags, context.args)
    if tags_difference is not None:
        yield tags_difference
    tabs_difference = _tabs_difference(tabs, context.labels)
    if tabs_difference is not None:
        yield tabs_difference


def differences(fields: dict[str, str], reference: _Reference) -> Iterator[_Difference]:
    args = unpack(fields)
    properties = [f"{k}: {v}" for k, v in gem_properties(args)]
    sections, labels, quality = _sections(args)
    context = _Context(args, sections, labels, quality, properties)
    yield from _reference_differences(reference, context)


def _unique_references(
    refs: Mapping[str, _Reference],
) -> defaultdict[str, list[_Reference]]:
    catalog: defaultdict[str, list[_Reference]] = defaultdict(list)
    for ref in refs.values():
        title = ref.get("title")
        if title is None:
            msg = "Reference is missing a title"
            raise ValueError(msg)
        options = catalog[normalize(title)]
        if not any(o["tags"] == ref["tags"] and o["parts"] == ref["parts"] for o in options):
            options.append(ref)
    return catalog


def compare(
    audit: _Audit, refs: Mapping[str, _Reference]
) -> Iterator[tuple[_Record, str, list[_Difference]]]:
    if audit["language"] != "English":
        msg = "Expected an English audit"
        raise ValueError(msg)
    catalog = _unique_references(refs)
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


def _load_options(argv: list[str] | None = None) -> _Options:
    parser = argparse.ArgumentParser(description=__doc__)
    assert parser.add_argument("audit", type=Path) is not None
    assert parser.add_argument("references", type=Path) is not None
    assert parser.add_argument("output", type=Path) is not None
    options = _Options()
    assert parser.parse_args(argv, namespace=options) is not None
    return options


def main(argv: list[str] | None = None) -> None:
    options = _load_options(argv)
    audit = msgspec.json.Decoder(_Audit).decode(options.audit.read_text(encoding="utf-8"))
    refs = msgspec.json.Decoder(dict[str, _Reference]).decode(
        options.references.read_text(encoding="utf-8")
    )
    coverage: Counter[str] = Counter()
    with options.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(
            ["name", "variant", "status", "field", "section", "reference", "local candidates"]
        )
        for row, status, issues in compare(audit, refs):
            coverage[status] += 1
            if issues:
                coverage["flagged"] += 1
            for issue in issues or [("", "", "", "")]:
                writer.writerow([row["name"], row.get("variant", ""), status, *issue])
    print(audit.get("build", ""), dict(coverage))


if __name__ == "__main__":
    main()
