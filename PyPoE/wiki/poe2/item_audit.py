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
    except (
        FileNotFoundError,
        KeyError,
        AttributeError,
        TypeError,
        ParserError,
        ValueError,
        MissingBundleError,
    ):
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


def _has(index, rowid: int | None) -> bool:
    if index is None:
        return True  # A missing table in a small fixture cannot prove a zero.
    if rowid is None:
        return False
    try:
        return bool(index.get(rowid))
    except (AttributeError, TypeError):
        return False


def _row_id(row) -> str:
    try:
        return str(game_id(row))
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        return ""


def _row_cell(row, name: str, default: object = "") -> object:
    try:
        value = row[name]
    except (KeyError, TypeError, AttributeError, IndexError):
        return default
    return default if value is None else value


def _row_name(row) -> str:
    return str(_row_cell(row, "Name", "") or "")


def _row_kind(row) -> str:
    return _row_id(_row_cell(row, "ItemClass", ""))


def _safe_get(row, key: str) -> object:
    if not hasattr(row, "get"):
        return None
    try:
        return row.get(key)
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def _row_parent(row) -> str | None:
    value = _safe_get(row, "InheritsFrom")
    return value if isinstance(value, str) else None


def _definitions(context, row):
    """Yield the item's own and inherited ``.it`` definitions, nearest first."""
    seen: set[str] = set()
    metadata = _row_id(row)
    parent = _row_parent(row)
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
            extends = getattr(definition, "extends", None)
            parent = extends if isinstance(extends, str) else parent
        metadata = ""


def _definition_section(definitions, name: str) -> bool:
    for definition in definitions:
        if definition is None:
            continue
        try:
            if name in definition:
                return True
        except (TypeError, KeyError, AttributeError):
            continue
    return False


def _optional_currency(context, row) -> bool:
    kind = _row_kind(row)
    section = OPTIONAL_CURRENCY_SECTIONS.get(kind)
    if section is None:
        return False
    definitions = list(_definitions(context, row))
    return _definition_section(definitions, section) and not _definition_section(
        definitions, "Stack"
    )


def _soulcore_matches(soulcore, rowid: int | None, metadata: str) -> bool:
    if not hasattr(soulcore, "get"):
        return False
    base = _safe_get(soulcore, "BaseItemType")
    if rowid is not None and base == rowid:
        return True
    return bool(metadata) and _row_id(base) == metadata


def _ancient_limit(soulcore) -> bool:
    if not hasattr(soulcore, "get"):
        return False
    try:
        limit = soulcore.get("Limit")
        return limit is not None and game_id(limit) == "AncientAugment"
    except (KeyError, TypeError, AttributeError, ValueError):
        return False


def _currency_join_optional(context, row) -> bool:
    if _optional_currency(context, row):
        return True
    kind = _row_kind(row)
    metadata = _row_id(row)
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
    rowid = getattr(row, "rowid", None)
    try:
        ensure = getattr(table, "ensure_index", None)
        if ensure is not None:
            ensure("BaseItemType")
        matches = table.index["BaseItemType"].get(rowid)
    except (AttributeError, KeyError, TypeError, ValueError):
        matches = None
    if not matches:
        try:
            matches = [
                soulcore for soulcore in table if _soulcore_matches(soulcore, rowid, metadata)
            ]
        except (TypeError, AttributeError, KeyError, ValueError):
            return False
    if not isinstance(matches, list):
        matches = [matches]
    return any(_ancient_limit(soulcore) for soulcore in matches)


def _issue_code(reason: str) -> tuple[str, str]:
    if match := _MISSING_JOIN.search(reason):
        table = match[1]
        if not table.endswith(".dat64"):
            table += ".dat64"
        return "missing_join", f"No matching {table} record"
    lowered = reason.casefold()
    if "no item name" in lowered or "blank name" in lowered:
        return "blank_name", reason
    if "no unambiguous draft name" in lowered or "no explicit" in lowered:
        return "missing_page_identity", reason
    return "held_draft", reason


def _normalize_skipped(skipped) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for entry in skipped:
        try:
            if len(entry) == 3:
                topic, title, reason = entry
            elif len(entry) == 2:
                topic, (title, reason) = "items", entry
            else:
                continue
        except (TypeError, ValueError):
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
    draft_list = [draft for draft in drafts if draft.game == 2 and draft.topic == "items"]
    normalized_skipped = _normalize_skipped(skipped)
    held = sum(1 for draft in draft_list if draft.hold)
    rr = getattr(context, "rr", {})
    table = _table(rr, "BaseItemTypes.dat64")
    if table is None:
        return ItemAudit(
            0,
            0,
            0,
            len(draft_list),
            len(normalized_skipped),
            held,
            (
                ItemIssue(
                    "missing_join",
                    "",
                    "BaseItemTypes.dat64",
                    "BaseItemTypes.dat64 is missing or unreadable",
                ),
            ),
        )
    try:
        rows = list(table)
    except (
        FileNotFoundError,
        KeyError,
        AttributeError,
        TypeError,
        ParserError,
        ValueError,
        MissingBundleError,
    ):
        return ItemAudit(
            0,
            0,
            0,
            len(draft_list),
            len(normalized_skipped),
            held,
            (
                ItemIssue(
                    "missing_join",
                    "",
                    "BaseItemTypes.dat64",
                    "BaseItemTypes.dat64 is missing or unreadable",
                ),
            ),
        )

    issues: list[ItemIssue] = []
    seen: set[tuple[str, str, str]] = set()

    def add(code: str, metadata: str, title: str, detail: str) -> None:
        key = (code, metadata, detail)
        if key not in seen:
            seen.add(key)
            issues.append(ItemIssue(code, metadata, title, detail))

    visible: list[object] = []
    for row in rows:
        try:
            visible.extend(_visible_items([row]))
        except (KeyError, TypeError, AttributeError, ValueError, IndexError):
            add(
                "malformed_source_row",
                _row_id(row),
                _row_name(row),
                "BaseItemTypes row is malformed",
            )
    by_metadata: dict[str, list[object]] = defaultdict(list)
    for row in rows:
        by_metadata[_row_id(row)].append(row)
    visible_by_metadata = {_row_id(row): row for row in visible}
    excluded = len(rows) - len(visible)

    # Duplicate client identities cannot be resolved by metadata_id alone.
    for metadata, group in by_metadata.items():
        if len(group) > 1:
            titles = ", ".join(_row_name(row) for row in group)
            add(
                "duplicate_source_identity",
                metadata,
                titles,
                f"{len(group)} BaseItemTypes rows share {metadata}",
            )

    drafted: set[str] = set()
    drafted_titles: dict[str, str] = {}
    titles: dict[str, str] = {}
    for draft in draft_list:
        metadata = draft.key.metadata if draft.key else ""
        if not metadata:
            add("unknown_draft_identity", "", draft.title, "Draft has no game metadata ID")
            continue
        if metadata in drafted:
            add(
                "duplicate_draft_identity",
                metadata,
                draft.title,
                f"Drafts for {drafted_titles.get(metadata, '')} and {draft.title} share {metadata}",
            )
        else:
            drafted_titles[metadata] = draft.title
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
            source_class = _row_kind(source)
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
            named = [row for row in visible if _row_name(row) == title]
            if len(named) == 1:
                metadata = _row_id(named[0])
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
        add(code, metadata, _row_name(source) or title, detail)

    for metadata in sorted(drafted & skipped_ids):
        source = visible_by_metadata.get(metadata)
        title = _row_name(source) if source is not None else drafted_titles.get(metadata, "")
        add(
            "drafted_and_skipped",
            metadata,
            title,
            "Row has both a draft and a skip record",
        )

    # Source joins the builder relies on. Only reviewed exceptions may skip
    # them; missing tables are integrity problems, not an empty result set.
    quest_index = _index(rr, "QuestItems.dat64")
    currency_index = _index(rr, "CurrencyItems.dat64")
    attribute_index = _index(rr, "AttributeRequirements.dat64")
    for row in visible:
        metadata = _row_id(row)
        title = _row_name(row)
        kind = _row_kind(row)
        rowid = getattr(row, "rowid", None)
        if kind == "QuestItem" and (
            quest_index is None or rowid is None or not _has(quest_index, rowid)
        ):
            add("missing_join", metadata, title, "No matching QuestItems.dat64 record")
        if (
            (kind in CURRENCY_CLASSES or kind in {"StackableCurrency", "SoulCore"})
            and not _currency_join_optional(context, row)
            and (currency_index is None or rowid is None or not _has(currency_index, rowid))
        ):
            add("missing_join", metadata, title, "No matching CurrencyItems.dat64 record")
        if (
            kind in _ATTRIBUTE_CLASSES
            and metadata not in MISSING_ATTRIBUTE_REQUIREMENTS
            and (attribute_index is None or rowid is None or not _has(attribute_index, rowid))
        ):
            add("missing_join", metadata, title, "No matching AttributeRequirements.dat64 record")

    for metadata, row in visible_by_metadata.items():
        if metadata not in drafted and metadata not in skipped_ids:
            add(
                "unaccounted_row",
                metadata,
                _row_name(row),
                "Visible BaseItemTypes row has no draft or skip record",
            )

    issues.sort(key=lambda issue: (issue.metadata_id, issue.code, issue.detail))
    return ItemAudit(
        total_rows=len(rows),
        visible_rows=len(visible),
        excluded_rows=excluded,
        drafts=len(draft_list),
        skipped=len(normalized_skipped),
        held=held,
        issues=tuple(issues),
    )


# Small local typing helper for callers that only have a context-like object.
__all__ = ["ItemAudit", "ItemIssue", "audit_base_items"]
