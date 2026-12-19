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
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, TypeGuard, runtime_checkable

from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.game.storage.common import ParserError
from pypoe.game.storage.filesystem import MissingBundleError
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.article import comparison_fields

if TYPE_CHECKING:
    from pypoe.export.draft import Draft
from pypoe.wiki.poe2.item_constants import (
    MISSING_ATTRIBUTE_REQUIREMENTS,
    OPTIONAL_OMEN_CURRENCY,
    OPTIONAL_SOULCORE_CURRENCY,
    WEAPON_CLASSES,
)
from pypoe.wiki.poe2.items import (
    CURRENCY_CLASSES,
    OPTIONAL_CURRENCY_SECTIONS,
    visible_items,
)

_METADATA = re.compile(r"Metadata/[\w/-]+")
_CURRENCY_JOIN_CLASSES = frozenset((*CURRENCY_CLASSES, "StackableCurrency", "SoulCore"))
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


@runtime_checkable
class _NamedRow(Protocol):
    def __getitem__(self, key: str, /) -> object: ...


@runtime_checkable
class _LookupRow(Protocol):
    def get(self, key: str, /) -> object: ...


@runtime_checkable
class _Container(Protocol):
    def __contains__(self, key: object, /) -> bool: ...


@runtime_checkable
class _Extends(Protocol):
    extends: object


@runtime_checkable
class _Reader(Protocol):
    def __getitem__(self, name: str, /) -> object: ...


@runtime_checkable
class _TableLike(Protocol):
    index: Mapping[str, object]

    def __getitem__(self, item: int, /) -> object: ...

    def __iter__(self) -> Iterator[object]: ...

    def ensure_index(self, column: str, /) -> None: ...


@runtime_checkable
class _HasRowId(Protocol):
    rowid: object


@runtime_checkable
class _AuditContext(Protocol):
    rr: object
    it: object


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _is_sequence(value: object) -> TypeGuard[tuple[object, ...] | list[object]]:
    return isinstance(value, (tuple, list))


def _row_rowid(row: object) -> int | None:
    if isinstance(row, _HasRowId) and type(row.rowid) is int:
        return row.rowid
    return None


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


def _table(rr: object, name: str) -> _TableLike | None:
    if not isinstance(rr, _Reader):
        return None
    try:
        table = rr[name]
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
    return table if isinstance(table, _TableLike) else None


def _index(rr: object, name: str, key: str = "BaseItemType") -> Mapping[object, object] | None:
    table = _table(rr, name)
    if table is None:
        return None
    try:
        if hasattr(table, "ensure_index"):
            table.ensure_index(key)
        value = table.index.get(key)
    except (AttributeError, FileNotFoundError, KeyError, TypeError, ParserError, ValueError):
        return None
    return value if _is_mapping(value) else None


def _has(index: Mapping[object, object] | None, rowid: int | None) -> bool:
    if index is None:
        return True  # A missing table in a small fixture cannot prove a zero.
    if rowid is None:
        return False
    try:
        return bool(index.get(rowid))
    except (AttributeError, TypeError):
        return False


def _row_id(row: object) -> str:
    try:
        return str(game_id(row))
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        return ""


def _row_cell(row: object, name: str, default: object = "") -> object:
    if not isinstance(row, _NamedRow):
        return default
    try:
        value = row[name]
    except (KeyError, TypeError, AttributeError, IndexError):
        return default
    return default if value is None else value


def _row_name(row: object) -> str:
    return str(_row_cell(row, "Name", "") or "")


def _row_kind(row: object) -> str:
    return _row_id(_row_cell(row, "ItemClass", ""))


def _safe_get(row: object, key: str) -> object:
    if not isinstance(row, _LookupRow):
        return None
    try:
        return row.get(key)
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def _row_parent(row: object) -> str | None:
    value = _safe_get(row, "InheritsFrom")
    return value if isinstance(value, str) else None


def _definitions(context: _AuditContext, row: object) -> Iterator[object]:
    """
    Yield the item's own and inherited ``.it`` definitions, nearest first.

    Yields:
        The computed values.
    """
    seen: set[str] = set()
    metadata = _row_id(row)
    parent = _row_parent(row)
    it = context.it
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
        definition: object = None
        if isinstance(it, _Reader):
            try:
                definition = it[path + ".it"]
            except (
                AttributeError,
                FileNotFoundError,
                KeyError,
                MissingBundleError,
                ParserError,
                TypeError,
                ValueError,
            ):
                definition = None
        if definition is not None:
            yield definition
            if isinstance(definition, _Extends) and isinstance(definition.extends, str):
                parent = definition.extends
        metadata = ""


def _definition_section(definitions: Iterable[object], name: str) -> bool:
    for definition in definitions:
        if definition is None or not isinstance(definition, _Container):
            continue
        try:
            if name in definition:
                return True
        except (TypeError, KeyError, AttributeError):
            continue
    return False


def _optional_currency(context: _AuditContext, row: object) -> bool:
    kind = _row_kind(row)
    section = OPTIONAL_CURRENCY_SECTIONS.get(kind)
    if section is None:
        return False
    definitions = list(_definitions(context, row))
    return _definition_section(definitions, section) and not _definition_section(
        definitions, "Stack"
    )


def _soulcore_matches(soulcore: object, rowid: int | None, metadata: str) -> bool:
    if not isinstance(soulcore, _LookupRow):
        return False
    base = _safe_get(soulcore, "BaseItemType")
    if rowid is not None and base == rowid:
        return True
    return bool(metadata) and _row_id(base) == metadata


def _ancient_limit(soulcore: object) -> bool:
    if not isinstance(soulcore, _LookupRow):
        return False
    try:
        limit = soulcore.get("Limit")
        return limit is not None and game_id(limit) == "AncientAugment"
    except (KeyError, TypeError, AttributeError, ValueError):
        return False


def _match_rows(matches: object) -> list[object]:
    if isinstance(matches, IndexResult):
        return list(matches)
    if isinstance(matches, (DatRecord, Mapping)):
        return [matches]
    if _is_sequence(matches):
        result: list[object] = []
        result.extend(matches)
        return result
    return []


def _soulcore_optional(context: _AuditContext, row: object, metadata: str) -> bool:
    table = _table(context.rr, "SoulCores.dat64")
    if table is None:
        return False
    rowid = _row_rowid(row)
    matches: object = None
    try:
        table.ensure_index("BaseItemType")
        bucket = table.index.get("BaseItemType")
        if _is_mapping(bucket):
            matches = bucket.get(rowid)
    except (AttributeError, KeyError, TypeError, ValueError):
        matches = None
    rows = _match_rows(matches)
    if not rows:
        try:
            rows = [soulcore for soulcore in table if _soulcore_matches(soulcore, rowid, metadata)]
        except (TypeError, AttributeError, KeyError, ValueError):
            return False
    return any(_ancient_limit(soulcore) for soulcore in rows)


def _currency_join_optional(context: _AuditContext, row: object) -> bool:
    if _optional_currency(context, row):
        return True
    kind = _row_kind(row)
    metadata = _row_id(row)
    if kind == "Omen":
        return metadata in OPTIONAL_OMEN_CURRENCY
    if kind != "SoulCore":
        return False
    return metadata in OPTIONAL_SOULCORE_CURRENCY or _soulcore_optional(context, row, metadata)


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


_POE2_GAME = 2
_SKIPPED_WITH_TOPIC = 3
_SKIPPED_WITHOUT_TOPIC = 2


def _normalize_skipped(skipped: Iterable[object]) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for entry in skipped:
        if not _is_sequence(entry):
            continue
        if len(entry) == _SKIPPED_WITH_TOPIC:
            topic, title, reason = entry
        elif len(entry) == _SKIPPED_WITHOUT_TOPIC:
            topic = "items"
            title, reason = entry
        else:
            continue
        if topic == "items":
            result.append((str(title), str(reason)))
    return result


def audit_base_items(
    context: _AuditContext, drafts: Iterable[Draft], skipped: Iterable[object] = ()
) -> ItemAudit:
    """Audit one PoE 2 base-item export against its client rows.

    ``drafts`` is usually ``inventory.pages["items"]`` and ``skipped`` is
    ``inventory.skipped``.  The function never raises for malformed source
    data; every anomaly becomes an :class:`ItemIssue`.

    Returns:
        The computed value.
    """
    draft_list = [draft for draft in drafts if draft.game == _POE2_GAME and draft.topic == "items"]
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
            visible.extend(visible_items([row]))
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
            duplicate_titles = ", ".join(_row_name(row) for row in group)
            add(
                "duplicate_source_identity",
                metadata,
                duplicate_titles,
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
        skipped_ids.update(matches)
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
        rowid = _row_rowid(row)
        if kind == "QuestItem" and (
            quest_index is None or rowid is None or not _has(quest_index, rowid)
        ):
            add("missing_join", metadata, title, "No matching QuestItems.dat64 record")
        if (
            kind in _CURRENCY_JOIN_CLASSES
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
