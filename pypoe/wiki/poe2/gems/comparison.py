"""Compare gem projections by stable game IDs, not names or DAT row numbers."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, NotRequired, TypedDict

import msgspec

from pypoe.game.source.builds import PatchVersion
from pypoe.wiki.gem_format import gem_field
from pypoe.wiki.poe2.gems.infobox import GEM_TABLES, decode_gem, gem_key, gem_table_rows
lazy from pypoe.export.draft import ItemKey

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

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
    if gem_field(key).stat_text:
        return re.sub(r"<br>\r?\n[ \t]*", "<br>", value)
    return value


def normalized_field(key: str, value: str) -> str | list[list[str]]:
    """
    Ignore presentation-only whitespace and expand MediaWiki's escaped pipes.

    Returns:
        The computed value.
    """
    value = value.strip().replace("{{!}}", "|")
    if key in GEM_TABLES:
        return gem_table_rows(key, value)
    if bool(SECTION_TEXT.fullmatch(key)):
        return "\n".join(line.strip() for line in value.splitlines())
    return normalize_stat_text(key, value)


def projection_fields(arguments: Mapping[str, str]) -> dict[str, str]:
    """
    Validate raw Item arguments before comparing them to an audit or an article.

    Returns:
        The computed value.
    """
    return decoded_fields(decode_gem(arguments))


def decoded_fields(decoded: Mapping[str, str]) -> dict[str, str]:
    """
    Use cell addresses for diffs so alignment and stat slot shifts don't cause churn.

    Returns:
        The computed value.
    """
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
                    if bool(cell):
                        fields[f"{address}.{column}"] = cell
            elif key in {"gem_stats", "gem_quality_stats"}:
                fields[f"{address}.{row[2]}"] = row[3]
            else:
                fields[address] = row[1]
    return fields


def _index(records: Iterable[Record]) -> dict[tuple[str, str | None], Record]:
    index: dict[tuple[str, str | None], Record] = {}
    for row in records:
        key = (row["id"], row["variant"])
        if key in index:
            raise ValueError(f"Duplicate gem audit identity: {key}")
        index[key] = row
    return index


def audit_status(row: Record) -> str:
    """
    Only an error-free, visible gem without review findings can be checked.

    Returns:
        The computed value.
    """
    if any(entry["severity"] == "error" for entry in row["findings"]):
        return "error"
    if bool(row.get("internal_reason")):
        return "internal"
    return "review" if bool(row["findings"]) else "checked"


class _Report(TypedDict):
    audit_version: int
    language: str
    build: str
    bundle_index_sha256: str
    counts: dict[str, int]
    records: list[Record]
    selected_metadata_ids: NotRequired[list[str]]


def _baseline_key(row: Record) -> ItemKey:
    fields = row.get("fields")
    if (
        not bool(fields)
        or not bool(row["name"].strip())
        or any(
            entry.get("severity") != "review"
            or not isinstance(entry.get("check"), str)
            or not bool(entry["check"])
            for entry in row["findings"]
        )
    ):
        raise ValueError("Baseline must be a complete gem audit without errors")
    if row.get("status") != audit_status(row):
        raise ValueError(f"Gem audit baseline status contradicts findings for {row['id']}")
    try:
        key = gem_key(fields)
    except ValueError as exc:
        raise ValueError(f"Invalid gem audit baseline for {row['id']}: {exc}") from exc
    if (
        row["id"] != key.metadata
        or row["variant"] != (key.variant or None)
        or row["effect"] != (key.skill or None)
        or row["game_class"] != fields["class_id"]
        or normalized_field("name", row["name"]) != fields.get("name")
    ):
        raise ValueError(
            f"Gem audit baseline identity differs from exported fields for {row['id']}"
        )
    return key


@dataclass(frozen=True, slots=True)
class Baseline:
    """A complete, error-free audit indexed by the same identities used for comparison."""

    build: str
    digest: str
    records: dict[tuple[str, str | None], Record]
    artwork: dict[ItemKey, bool]

    @classmethod
    def parse(cls, raw: object, language: str) -> Baseline:
        try:
            report = msgspec.convert(raw, type=_Report)
            build = PatchVersion(report["build"])
        except ValueError as exc:
            raise ValueError(f"Invalid gem audit baseline: {exc}") from exc
        if report["audit_version"] != AUDIT_VERSION:
            raise ValueError("Incompatible gem audit baseline; regenerate it with this exporter")
        if "selected_metadata_ids" in report:
            raise ValueError("A targeted gem export cannot be a baseline. Use a full gem audit.")
        if report["language"] != language:
            raise ValueError(f"Gem audit baseline must use the same language ({language})")
        digest, rows = report["bundle_index_sha256"], report["records"]
        if not bool(rows) or not bool(re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("Incomplete gem audit baseline")
        records = _index(rows)
        artwork = {_baseline_key(row): row.get("status") == "checked" for row in rows}
        counts = report["counts"]
        if bool(counts.keys() - {"checked", "review", "internal", "error"}) or Counter(
            counts
        ) != Counter(row.get("status") for row in rows):
            raise ValueError(
                "Gem audit baseline counts do not match its records; use the complete, unfiltered report"
            )
        return cls(build.value, digest, records, artwork)


def _fields(row: Record) -> dict[str, str]:
    fields = row.get("fields")
    return fields if fields is not None else {}


def compare_audits(baseline: Baseline, records: Sequence[Record]) -> dict[str, object]:
    """
    Report changes separately from same-build correctness checks.

    Returns:
        The computed value.
    """
    before = baseline.records
    # Even a failed projection may contain fields for diagnostics. A failed
    # sibling cannot establish that an old variant disappeared in this patch.
    failed = {row["id"] for row in records if "fields" not in row or row.get("status") == "error"}
    after = _index(row for row in records if "fields" in row and row.get("status") != "error")

    def identity(row: Record) -> dict[str, object]:
        return {
            "id": row["id"],
            "variant": row["variant"],
            "effect": row["effect"],
            "name": row["name"],
        }

    added = [identity(row) for key, row in after.items() if key not in before]
    removed = [
        identity(row) for key, row in before.items() if key not in after and key[0] not in failed
    ]
    changed: list[dict[str, object]] = []
    for key, row in after.items():
        if key not in before:
            continue
        old, new = _fields(before[key]), _fields(row)
        differences = {
            name: {"before": old.get(name), "after": new.get(name)}
            for name in sorted(old.keys() | new.keys())
            if old.get(name) != new.get(name)
        }
        previous = before[key]
        if (
            bool(differences)
            or previous["findings"] != row["findings"]
            or previous.get("untranslated_stats") != row.get("untranslated_stats")
            or previous.get("internal_reason") != row.get("internal_reason")
        ):
            changed.append(
                identity(row)
                | {
                    "fields": differences,
                    "previous_findings": previous["findings"],
                    "previous_status": previous.get("status"),
                }
            )
    return {
        "build": baseline.build,
        "bundle_index_sha256": baseline.digest,
        "added": added,
        "removed": removed,
        "changed": changed,
        "unavailable": sorted(failed),
    }
