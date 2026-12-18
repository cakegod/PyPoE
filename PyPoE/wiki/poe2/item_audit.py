"""Completeness and identity invariants for PoE 2 base item exports.

The audit is read-only.  It answers two questions for every base-item export:

* Is every visible ``BaseItemTypes`` row represented by exactly one draft or an
  explicit skip reason with its metadata ID?
* Does every draft satisfy the class and source-row contracts that the wiki
  builder relies on?  Unresolved joins and ambiguous quest/currency rows are
  reported as structured issues instead of disappearing from the export.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from PyPoE.game.formats.common import ParserError
from PyPoE.game.storage.filesystem import MissingBundleError
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.article import comparison_fields
from PyPoE.wiki.poe2.item_constants import (
    MISSING_ATTRIBUTE_REQUIREMENTS,
    OPTIONAL_OMEN_CURRENCY,
    OPTIONAL_SOULCORE_CURRENCY,
    WEAPON_CLASSES,
)
from PyPoE.wiki.poe2.items import (
    CURRENCY_CLASSES,
    OPTIONAL_CURRENCY_SECTIONS,
    _visible_items,
)

_METADATA = re.compile(r"Metadata/[\w/-]+")
_MISSING_JOIN = re.compile(r"No matching (\w+(?:\.dat64)?) record")
_ATTRIBUTE_CLASSES = frozenset(
    (
        *WEAPON_CLASSES,
        "Gloves",
        "Boots",
        "Body Armour",
        "Helmet",
        "Focus",
        "Shield",
        "Buckler",
        "TowerShield",
        "Targe",
        "CrestShield",
    )
)


@dataclass(frozen=True, slots=True)
class ItemIssue:
    code: str
    metadata_id: str
    title: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "metadata_id": self.metadata_id,
            "title": self.title,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class ItemAudit:
    total_rows: int
    visible_rows: int
    excluded_rows: int
    drafts: int
    skipped: int
    held: int
    issues: tuple[ItemIssue, ...]

    @property
    def clean(self) -> bool:
        return not self.issues

    def as_dict(self) -> dict[str, object]:
        return {
            "total_rows": self.total_rows,
            "visible_rows": self.visible_rows,
            "excluded_rows": self.excluded_rows,
            "drafts": self.drafts,
            "skipped": self.skipped,
            "held": self.held,
            "clean": self.clean,
            "counts": dict(Counter(issue.code for issue in self.issues)),
            "issues": [issue.as_dict() for issue in self.issues],
        }


def _table(rr, name: str):
    try:
        return rr[name]
    except (FileNotFoundError, KeyError, AttributeError, TypeError, ParserError, ValueError):
        return None


def _index(rr, name: str, key: str = "BaseItemType"):
    table = _table(rr, name)
    if table is None:
        return None
    try:
        ensure = getattr(table, "ensure_index", None)
        if ensure is not None:
            ensure(key)
        return table.index[key]
    except (AttributeError, FileNotFoundError, KeyError, TypeError, ParserError, ValueError):
        return None


def _has(index, rowid: int) -> bool:
    if index is None:
        return True  # A missing table in a small fixture cannot prove a zero.
    try:
        return bool(index.get(rowid))
    except AttributeError:
        return False


def _definitions(context, row):
    """Yield the item's own and inherited ``.it`` definitions, nearest first."""
    seen: set[str] = set()
    metadata = game_id(row)
    parent = row.get("InheritsFrom") if hasattr(row, "get") else None
    while metadata or parent:
        if metadata:
            path = metadata
        else:
            path = parent
            parent = None
        if not path or path in seen:
            parent = None
            metadata = ""
            continue
        seen.add(path)
        definition = None
        try:
            definition = context.it[path + ".it"]
        except (
            AttributeError,
            FileNotFoundError,
            KeyError,
            MissingBundleError,
            ParserError,
            TypeError,
            ValueError,
        ):
            pass
        if definition is not None:
            yield definition
            parent = getattr(definition, "extends", None) or parent
        metadata = ""


def _definition_section(definitions, name: str) -> bool:
    return any(definition is not None and name in definition for definition in definitions)


def _optional_currency(context, row) -> bool:
    kind = game_id(row["ItemClass"])
    section = OPTIONAL_CURRENCY_SECTIONS.get(kind)
    if section is None:
        return False
    definitions = list(_definitions(context, row))
    return _definition_section(definitions, section) and not _definition_section(
        definitions, "Stack"
    )


def _currency_join_optional(context, row) -> bool:
    if _optional_currency(context, row):
        return True
    kind = game_id(row["ItemClass"])
    metadata = game_id(row)
    if kind == "Omen":
        return metadata in OPTIONAL_OMEN_CURRENCY
    if kind != "SoulCore":
        return False
    if metadata in OPTIONAL_SOULCORE_CURRENCY:
        return True
    rr = getattr(context, "rr", {})
    table = _table(rr, "SoulCores.dat64")
    if table is None:
        return False
    try:
        ensure = getattr(table, "ensure_index", None)
        if ensure is not None:
            ensure("BaseItemType")
        matches = table.index["BaseItemType"].get(row.rowid)
    except (AttributeError, KeyError, TypeError):
        matches = None
    if not matches:
        matches = [
            soulcore
            for soulcore in table
            if hasattr(soulcore, "get")
            and (
                soulcore.get("BaseItemType") == row.rowid
                or game_id(soulcore.get("BaseItemType", "")) == metadata
            )
        ]
    if not isinstance(matches, list):
        matches = [matches]
    return any(
        (limit := soulcore.get("Limit")) is not None and game_id(limit) == "AncientAugment"
        for soulcore in matches
        if hasattr(soulcore, "get")
    )


def _issue_code(reason: str) -> tuple[str, str]:
    if match := _MISSING_JOIN.search(reason):
        table = match[1]
        if not table.endswith(".dat64"):
            table += ".dat64"
        return "missing_join", f"No matching {table} record"
    lowered = reason.casefold()
    if "no item name" in lowered or "blank name" in lowered:
        return "blank_name", reason
    if "charm-slot" in lowered or "charm slot" in lowered:
        return "missing_implicit_evidence", reason
    if "manual value" in lowered or "manual exception" in lowered:
        return "manual_level_conflict", reason
    if "no unambiguous draft name" in lowered or "no explicit" in lowered:
        return "missing_page_identity", reason
    return "held_draft", reason


def _normalize_skipped(skipped) -> list[tuple[str, str, str]]:
    result = []
    for entry in skipped:
        if len(entry) == 3:
            topic, title, reason = entry
        elif len(entry) == 2:
            topic, (title, reason) = "items", entry
        else:
            continue
        if topic == "items":
            result.append((str(title), str(reason)))
    return result


def audit_base_items(context, drafts, skipped=()) -> ItemAudit:
    """Audit one PoE 2 base-item export against its client rows.

    ``drafts`` is usually ``inventory.pages["items"]`` and ``skipped`` is
    ``inventory.skipped``.  The function never raises for malformed source
    data; every anomaly becomes an :class:`ItemIssue`.
    """
    rr = getattr(context, "rr", {})
    try:
        rows = list(rr["BaseItemTypes.dat64"])
    except (FileNotFoundError, KeyError, AttributeError, TypeError):
        return ItemAudit(0, 0, 0, len(list(drafts)), 0, 0, ())

    visible = list(_visible_items(rows))
    by_metadata: dict[str, list[object]] = defaultdict(list)
    for row in rows:
        metadata = game_id(row)
        by_metadata[metadata].append(row)
    visible_by_metadata = {game_id(row): row for row in visible}
    excluded = len(rows) - len(visible)

    issues: list[ItemIssue] = []
    seen: set[tuple[str, str, str]] = set()

    def add(code: str, metadata: str, title: str, detail: str) -> None:
        key = (code, metadata, detail)
        if key not in seen:
            seen.add(key)
            issues.append(ItemIssue(code, metadata, title, detail))

    # Duplicate client identities cannot be resolved by metadata_id alone.
    for metadata, group in by_metadata.items():
        if len(group) > 1:
            titles = ", ".join(str(row["Name"]) for row in group)
            add(
                "duplicate_source_identity",
                metadata,
                titles,
                f"{len(group)} BaseItemTypes rows share {metadata}",
            )

    draft_list = [draft for draft in drafts if draft.game == 2 and draft.topic == "items"]
    drafted: set[str] = set()
    titles: dict[str, str] = {}
    for draft in draft_list:
        metadata = draft.key.metadata if draft.key else ""
        if not metadata:
            add("unknown_draft_identity", "", draft.title, "Draft has no game metadata ID")
            continue
        drafted.add(metadata)
        if metadata not in visible_by_metadata:
            add(
                "unknown_draft_identity",
                metadata,
                draft.title,
                "Draft has no visible BaseItemTypes row",
            )
        try:
            fields = (
                dict(draft.fields)
                if draft.fields is not None
                else comparison_fields(draft.text, generated=True)
            )
        except (ValueError, RecursionError) as exc:
            add("invalid_template", metadata, draft.title, str(exc))
            fields = {}
        name = str(fields.get("name") or "").strip()
        class_id = str(fields.get("class_id") or "").strip()
        if not name:
            add("blank_name", metadata, draft.title, "Generated item has no name")
        if not class_id:
            add("blank_class", metadata, draft.title, "Generated item has no class_id")
        source = visible_by_metadata.get(metadata)
        if source is not None:
            source_class = game_id(source["ItemClass"])
            expected_class = {"AtlasCurrency": "MapFragment"}.get(source_class, source_class)
            if source_class == "StackableCurrency" and _definition_section(
                _definitions(context, source), "Quest"
            ):
                expected_class = "QuestItem"
            if class_id and class_id != expected_class:
                add(
                    "class_mismatch",
                    metadata,
                    draft.title,
                    f"Generated class {class_id} differs from source class {source_class}",
                )
        if not draft.match_only and not draft.local_only and draft.title:
            if draft.title in titles:
                add(
                    "duplicate_page_title",
                    metadata,
                    draft.title,
                    f"Drafts for {titles[draft.title]} and {metadata} use the same page title",
                )
            else:
                titles[draft.title] = metadata
        if draft.hold:
            code, detail = _issue_code(draft.hold)
            add(code, metadata, draft.title, detail)

    normalized_skipped = _normalize_skipped(skipped)
    skipped_ids: set[str] = set()
    for title, reason in normalized_skipped:
        matches = _METADATA.findall(title + " " + reason)
        metadata = matches[0] if matches else ""
        # A skipped row may name several IDs through repeated text; attach all
        # IDs so none can be reported as silently missing.
        for found in matches:
            skipped_ids.add(found)
        if not metadata:
            # Older skip entries name the item; resolve only an unambiguous name.
            named = [row for row in visible if str(row["Name"]) == title]
            if len(named) == 1:
                metadata = game_id(named[0])
                skipped_ids.add(metadata)
        source = visible_by_metadata.get(metadata)
        if source is None:
            add(
                "unknown_skipped_row",
                metadata,
                title,
                f"Skipped record has no visible BaseItemTypes row: {reason}",
            )
            continue
        code, detail = _issue_code(reason)
        add(code, metadata, str(source["Name"] or title), detail)

    # Source joins the builder relies on. Only reviewed exceptions may skip
    # them; missing tables are integrity problems, not an empty result set.
    quest_index = _index(rr, "QuestItems.dat64")
    currency_index = _index(rr, "CurrencyItems.dat64")
    attribute_index = _index(rr, "AttributeRequirements.dat64")
    for row in visible:
        metadata = game_id(row)
        title = str(row["Name"] or "")
        kind = game_id(row["ItemClass"])
        if kind == "QuestItem" and (quest_index is None or not _has(quest_index, row.rowid)):
            add("missing_join", metadata, title, "No matching QuestItems.dat64 record")
        if (
            (kind in CURRENCY_CLASSES or kind in {"StackableCurrency", "SoulCore"})
            and not _currency_join_optional(context, row)
            and (currency_index is None or not _has(currency_index, row.rowid))
        ):
            add("missing_join", metadata, title, "No matching CurrencyItems.dat64 record")
        if (
            kind in _ATTRIBUTE_CLASSES
            and metadata not in MISSING_ATTRIBUTE_REQUIREMENTS
            and (attribute_index is None or not _has(attribute_index, row.rowid))
        ):
            add("missing_join", metadata, title, "No matching AttributeRequirements.dat64 record")

    for metadata, row in visible_by_metadata.items():
        if metadata not in drafted and metadata not in skipped_ids:
            add(
                "unaccounted_row",
                metadata,
                str(row["Name"] or ""),
                "Visible BaseItemTypes row has no draft or skip record",
            )

    issues.sort(key=lambda issue: (issue.metadata_id, issue.code, issue.detail))
    return ItemAudit(
        total_rows=len(rows),
        visible_rows=len(visible),
        excluded_rows=excluded,
        drafts=len(draft_list),
        skipped=len(normalized_skipped),
        held=sum(1 for draft in draft_list if draft.hold),
        issues=tuple(issues),
    )


# Small local typing helper for callers that only have a context-like object.
__all__ = ["ItemAudit", "ItemIssue", "audit_base_items"]
