"""Compare gem projections by stable game IDs, not names or DAT row numbers."""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import NotRequired, TypedDict

from PyPoE.wiki.poe2.gems.infobox import GEM_TABLES, decode_gem, gem_table_rows

AUDIT_VERSION = 2
SECTION_TEXT = re.compile(r"skill_section[1-9]\d*_text\Z")


class Record(TypedDict):
    name: str
    id: str
    effect: str | None
    variant: str | None
    fields: NotRequired[dict[str, str]]
    game_class: str
    findings: list[dict[str, object]]
    status: NotRequired[str]
    internal_reason: NotRequired[str]
    untranslated_stats: NotRequired[list[str]]


def normalize_stat_text(key: str, value: str) -> str:
    if re.fullmatch(r"(?:quality_type[1-9]\d*|static|level[1-9]\d*)_stat_text|stat_text", key):
        return re.sub(r"<br>\r?\n[ \t]*", "<br>", value)
    return value


def normalized_field(key: str, value: str) -> str | list[list[str]]:
    """Ignore presentation-only whitespace and expand MediaWiki's escaped pipes."""
    value = value.strip().replace("{{!}}", "|")
    if key in GEM_TABLES:
        return gem_table_rows(key, value)
    if SECTION_TEXT.fullmatch(key):
        return "\n".join(line.strip() for line in value.splitlines())
    return normalize_stat_text(key, value)


def projection_fields(arguments: Mapping[str, str]) -> dict[str, str]:
    """Validate raw Item arguments before comparing them to an audit or an article."""
    return decoded_fields(decode_gem(arguments))


def decoded_fields(decoded: Mapping[str, str]) -> dict[str, str]:
    """Use cell addresses for diffs so alignment and stat slot shifts don't cause churn."""
    fields: dict[str, str] = {}
    for key, value in decoded.items():
        field = normalized_field(key, value)
        if isinstance(field, str):
            fields[key] = field
            continue
        header, *rows = field
        for row in rows:
            address = f"{key}[{row[0]}]"
            if key == "gem_levels":
                fields[address] = "True"  # A level can exist without any dynamic columns.
                for column, cell in zip(header[1:], row[1:], strict=True):
                    if cell:
                        fields[f"{address}.{column}"] = cell
            elif key in {"gem_stats", "gem_quality_stats"}:
                fields[f"{address}.{row[2]}"] = row[3]
            else:
                fields[address] = row[1]
    return fields


def _index(records):
    index = {}
    for row in records:
        key = row["id"], row["variant"]
        if key in index:
            raise ValueError(f"Duplicate gem audit identity: {key}")
        index[key] = row
    return index


def validate_baseline(report, language: str) -> None:
    if not isinstance(report, dict) or report.get("audit_version") != AUDIT_VERSION:
        raise ValueError("Incompatible gem audit baseline; regenerate it with this exporter")
    if report.get("language") != language:
        raise ValueError(f"Gem audit baseline must use the same language ({language})")
    records = report.get("records")
    if (
        not isinstance(records, list)
        or not records
        or not report.get("build")
        or not report.get("bundle_index_sha256")
    ):
        raise ValueError("Incomplete gem audit baseline")
    for row in records:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or not isinstance(row.get("name"), str)
            or not isinstance(row.get("findings"), list)
            or not isinstance(row.get("variant", False), str | None)
            or not isinstance(row.get("effect", False), str | None)
            or row.get("status") not in ("checked", "review", "internal")
            or (row.get("status") == "internal" and not row.get("internal_reason"))
            or not isinstance(row.get("fields"), dict)
            or not row["fields"]
            or not all(isinstance(value, str) for value in row["fields"].values())
        ):
            raise ValueError("Baseline must be a complete gem audit without errors")
    _index(records)
    if "counts" in report:
        counts = report["counts"]
        actual = Counter(row["status"] for row in records)
        if (
            not isinstance(counts, dict)
            or any(type(value) is not int for value in counts.values())
            or Counter(counts) != actual
        ):
            raise ValueError(
                "Gem audit baseline counts do not match its records; use the complete, unfiltered report"
            )


def compare_audits(baseline, records: Sequence[Record]):
    """Report changes separately from same-build correctness checks."""
    before = _index(baseline["records"])
    after = _index(row for row in records if "fields" in row)
    failed = {row["id"] for row in records if "fields" not in row}

    def identity(row):
        return {key: row[key] for key in ("id", "variant", "effect", "name")}

    added = [identity(row) for key, row in after.items() if key not in before]
    removed = [
        identity(row) for key, row in before.items() if key not in after and key[0] not in failed
    ]
    changed = []
    for key, row in after.items():
        if key not in before:
            continue
        old, new = before[key]["fields"], row["fields"]
        differences = {
            name: {"before": old.get(name), "after": new.get(name)}
            for name in sorted(old.keys() | new.keys())
            if old.get(name) != new.get(name)
        }
        if (
            differences
            or before[key]["findings"] != row["findings"]
            or before[key].get("untranslated_stats") != row.get("untranslated_stats")
            or before[key].get("internal_reason") != row.get("internal_reason")
        ):
            changed.append(
                identity(row)
                | {
                    "fields": differences,
                    "previous_findings": before[key]["findings"],
                    "previous_status": before[key]["status"],
                }
            )
    return {
        "build": baseline["build"],
        "bundle_index_sha256": baseline["bundle_index_sha256"],
        "added": added,
        "removed": removed,
        "changed": changed,
        "unavailable": sorted(failed),
    }
