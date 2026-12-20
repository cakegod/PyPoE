"""Read-only checks for retired bases still present in BaseItemTypes."""

import re
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol, cast, runtime_checkable
lazy from collections.abc import Sequence

from mwparserfromhell.nodes import Tag, Text, Wikilink

from pypoe.wiki.poe2.article import ArticleTemplate, comparison_fields
from pypoe.wiki.poe2.item_constants import LEGACY_METADATA_ALIASES
from pypoe.wiki.release.tooltips import TOOLTIPS
lazy from pypoe.export.draft import Draft
lazy from pypoe.wiki.api import Snapshot


@dataclass(frozen=True, slots=True)
class Retirement:
    reason: str
    fields: list[str]


prepared_removals: ContextVar[dict[str, str] | None] = ContextVar("prepared_removals", default=None)

_VERSION = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}[a-z]?")
_ROMAN = re.compile(r"(?:I|II|III|IV|V|VI|VII|VIII|IX|X)")


def _version_key(version: str) -> tuple[tuple[int, ...], str]:
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+){1,})([a-z]?)", version)
    if not match:
        raise ValueError(f"Invalid version {version!r}")
    numbers = tuple(int(part) for part in match[1].split("."))
    if len(numbers) > _MAX_VERSION_PARTS:
        raise ValueError(f"Invalid version {version!r}")
    return (numbers + (0,) * (_MAX_VERSION_PARTS - len(numbers))), match[2]


_HISTORICAL_TEMPLATE = re.compile(
    r"\{\{\s*(?:Template\s*:\s*)?Historical[\s_]+content\s*[|}]", re.IGNORECASE
)
_UNRELEASED_TEMPLATE = re.compile(r"\{\{\s*(?:Template\s*:\s*)?Unreleased\s*[|}]", re.IGNORECASE)
_EXACT_REMOVAL = re.compile(
    r"^(?:Drop disabled|Removed from the game|No longer in game|Can no longer be found)\.$",
    re.IGNORECASE,
)
_IMPLICIT_REMOVAL = re.compile(r"^Can no longer be found\.", re.IGNORECASE)
_REMOVAL_PARTS = (
    r"(?:",
    r"\bno longer (?:drop(?:s)?(?: and have been disabled)?|be (?:obtained|found)|obtainable|in game)\b|",
    r"\bcan no longer (?:drop|be obtained|be found)\b|",
    r"\b(?:is|are) unable to drop\b|",
    r"\b(?:has|have) been (?:removed|disabled)\b|",
    r"\bdisabled from dropping\b|",
    r"\bwill be deleted\b|",
    r"\bmarks the removal of\b",
    r")",
)
_REMOVAL = re.compile(
    "".join(_REMOVAL_PARTS),
    re.IGNORECASE,
)


_MAX_VERSION_PARTS = 6
_MIN_STEM_CHARS = 3


@runtime_checkable
class _NameMatcher(Protocol):
    def matches(self, other: object) -> bool: ...


@runtime_checkable
class _Parameter(Protocol):
    value: object


class _Row(Protocol):
    name: _NameMatcher

    def has(self, index: int) -> bool: ...
    def get(self, index: int) -> _Parameter: ...


@runtime_checkable
class _Nodes(Protocol):
    nodes: Sequence[object]


@runtime_checkable
class _TagLike(Protocol):
    wiki_markup: object


@runtime_checkable
class _Attribute(Protocol):
    name: object
    value: object


class _TagNode(Protocol):
    wiki_markup: object
    attributes: Sequence[_Attribute]
    contents: object


class _ArticleCode(Protocol):
    def get_sections(
        self, *, matches: object = None, levels: Sequence[int] | None = None
    ) -> list[object]: ...


class _Section(Protocol):
    def filter_templates(self, *, recursive: bool = True) -> list[object]:
        del self, recursive
        raise NotImplementedError


def _rows(article: ArticleTemplate) -> list[_Row]:
    code = cast(
        "_ArticleCode", cast("object", article.code)
    )  # cast: narrow the parser recursive section API.
    sections = code.get_sections(
        matches=r"(?i)^\s*(?:version history|legacy variants)\s*$", levels=[2]
    )
    rows: list[_Row] = []
    for section in sections:
        section_code = cast("_Section", section)
        for row in section_code.filter_templates(recursive=False):
            template = cast("_Row", row)
            if (
                template.name.matches("Version history table row")
                and template.has(1)
                and template.has(2)
            ):
                rows.append(template)
    return rows


def _hidden_tag(tag: _TagNode) -> bool:
    markup_value = tag.wiki_markup
    markup = (markup_value if isinstance(markup_value, str) else "").strip()
    if markup.startswith("<"):
        return True
    attributes: dict[str, str] = {}
    for attribute in tag.attributes:
        name = str(attribute.name).strip().casefold()
        value = "" if attribute.value is None else str(attribute.value)
        attributes[name] = value.strip()
    if "hidden" in attributes or attributes.get("aria-hidden", "").casefold() == "true":
        return True
    style = re.sub(r"\s+", "", attributes.get("style", "")).casefold()
    if re.search(r"(?:^|;)(?:display:none|visibility:hidden)(?:!important)?(?:;|$)", style):
        return True
    classes = attributes.get("class", "").casefold().split()
    return bool({"hidden", "d-none", "invisible"}.intersection(classes))


def _tag_text(value: Tag) -> str:
    tag = cast(
        "_TagNode", cast("object", value)
    )  # cast: parser attributes are exposed through a mutable list.
    return "" if _hidden_tag(tag) else _node_text(tag.contents)


def _sequence_nodes(value: object) -> Sequence[object] | None:
    if isinstance(value, (list, tuple)):
        return cast("Sequence[object]", value)
    if isinstance(value, _Nodes):
        return value.nodes
    return None


def _node_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (Text, str)):
        return str(value)
    if isinstance(value, Wikilink):
        return _node_text(value.text if value.text is not None else value.title)
    if isinstance(value, Tag):
        return _tag_text(value)
    if (nodes := _sequence_nodes(value)) is not None:
        return "".join(_node_text(node) for node in nodes)
    return ""


def _is_bullet(node: object) -> bool:
    return isinstance(node, _TagLike) and node.wiki_markup == "*"


def _lines(row: _Row) -> list[str]:
    """Plain top-level bullet lines in an active history row.

    Returns:
        The computed value."""
    value = row.get(2).value
    if not isinstance(value, _Nodes):
        return []
    nodes = value.nodes
    lines: list[str] = []
    index = 0
    while index < len(nodes):
        marker = nodes[index]
        if not _is_bullet(marker):
            index += 1
            continue
        end = index + 1
        while end < len(nodes) and not _is_bullet(nodes[end]):
            end += 1
        segment = _node_text(nodes[index + 1 : end]).strip()
        if segment:
            lines.append(segment.splitlines()[0].strip())
        index = end
    return lines


def _clean_line(line: str) -> str:
    return " ".join(line.split())


def _reintroduced(line: str) -> bool:
    return bool(
        re.search(
            r"\b(?:reintroduced|drop enabled|obtainable again|available again|re-enabled|reenabled)\b",
            line,
            re.IGNORECASE,
        )
    )


def _stem(word: str) -> str:
    if len(word) > _MIN_STEM_CHARS and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _mentions_item(line: str, name: str) -> bool:
    if not name:
        return False
    cleaned = re.sub(r"[']s\b", "", line.casefold())
    words: list[str] = re.findall(r"[a-z0-9]+", cleaned)
    line_stems = [_stem(word) for word in words]
    name_text = re.sub(r"[']s\b", "", name.casefold())
    name_words: list[str] = re.findall(r"[a-z0-9]+", name_text)
    name_stems = [_stem(word) for word in name_words]
    if not name_stems:
        return False
    width = len(name_stems)
    return any(
        line_stems[offset : offset + width] == name_stems
        for offset in range(len(line_stems) - width + 1)
    )


def _removal_line(line: str, name: str) -> str:
    if _EXACT_REMOVAL.fullmatch(line) or _IMPLICIT_REMOVAL.match(line):
        return line
    if re.match(r"^(?:A|An) bug\b|^Fixed\b", line, re.IGNORECASE):
        return ""
    if not _REMOVAL.search(line):
        return ""
    if _mentions_item(line, name):
        return line
    if re.match(r"^(?:The|This) item\b", line, re.IGNORECASE):
        return line
    return ""


def removal_note(article: ArticleTemplate, version: str, name: str = "") -> str:
    """Require a dated, active statement. A disabled flag alone is insufficient.

    Returns:
        The computed value."""
    rows = _rows(article)
    if not rows:
        return ""
    if any(_reintroduced(_clean_line(line)) for row in rows for line in _lines(row)):
        return ""
    for row in rows:
        if str(row.get(1).value).strip() != version:
            continue
        for line in _lines(row):
            cleaned = _clean_line(line)
            if matched := _removal_line(cleaned, name):
                return matched
    return ""


def _historical_removal(
    article: ArticleTemplate, released: str, build: str, name: str = ""
) -> tuple[str, str] | None:
    """Find dated removal evidence for a historical-template page without removal_version.

    Returns:
        The computed value."""
    try:
        release_key = _version_key(released)
        build_key = _version_key(build)
    except ValueError:
        return None
    rows = _rows(article)
    if not rows:
        return None
    if any(_reintroduced(_clean_line(line)) for row in rows for line in _lines(row)):
        return None
    for row in rows:
        version = str(row.get(1).value).strip()
        if not _VERSION.fullmatch(version):
            continue
        try:
            version_key = _version_key(version)
        except ValueError:
            continue
        if not (release_key < version_key <= build_key):
            continue
        for line in _lines(row):
            cleaned = _clean_line(line)
            if matched := _removal_line(cleaned, name):
                return version, matched
    return None


def _retirement_fields(before: dict[str, str], after: dict[str, str]) -> list[str]:
    keys = (set(before) | set(after) | (set(TOOLTIPS) & after.keys())) - {
        "rarity_id",
        "id",
    }
    return sorted(keys)


def _explicit_true(value: str) -> bool:
    return value.strip().casefold() in {"true", "yes", "1"}


@dataclass(frozen=True, slots=True)
class _RetirementDocument:
    before: dict[str, str]
    after: dict[str, str]
    history: ArticleTemplate
    historical: bool
    released: str
    removed: str
    in_game_false: bool


def _retirement_details(
    before: dict[str, str], *, historical: bool
) -> tuple[str, str, bool] | None:
    released = before.get("release_version", "").strip()
    removed = before.get("removal_version", "").strip()
    if (released and not _VERSION.fullmatch(released)) or (
        removed and not _VERSION.fullmatch(removed)
    ):
        return None
    in_game_false = before.get("is_in_game", "").strip().casefold() in {"false", "no", "0"}
    drop_disabled = before.get("drop_enabled", "").strip().casefold() == "false"
    if historical and (
        _explicit_true(before.get("is_in_game", ""))
        or _explicit_true(before.get("drop_enabled", ""))
    ):
        return None
    if not (in_game_false or drop_disabled):
        return None
    if historical and not (released or removed):
        return None
    if not before.get("name"):
        return None
    return released, removed, in_game_false


def _retirement_document(source: Draft, page: Snapshot) -> _RetirementDocument | None:
    try:
        before = comparison_fields(page.text)
        after = comparison_fields(source.text, generated=True)
        history = ArticleTemplate.read(page.text)
    except ValueError, RecursionError:
        return None
    historical_text = re.sub(r"<!--.*?-->", "", page.text, flags=re.DOTALL)
    if _UNRELEASED_TEMPLATE.search(historical_text):
        return None
    historical = bool(_HISTORICAL_TEMPLATE.search(historical_text))
    details = _retirement_details(before, historical=historical)
    if details is None:
        return None
    released, removed, in_game_false = details
    return _RetirementDocument(before, after, history, historical, released, removed, in_game_false)


def _retirement_name(document: _RetirementDocument) -> str | None:
    name = document.before.get("name", "")
    after_name = document.after.get("name", "")
    name_matches = name == after_name
    if document.historical and document.released and document.removed and not name_matches:
        name_matches = after_name.startswith(name + " ") and bool(
            _ROMAN.fullmatch(after_name[len(name) + 1 :])
        )
    return name if name_matches else None


def _retirement_class_matches(before: dict[str, str], after: dict[str, str]) -> bool:
    if before.get("class_id") == after.get("class_id"):
        return True
    return before.get("class_id") == "Shield" and after.get("class_id") in {
        "TowerShield",
        "CrestShield",
        "Targe",
    }


def _retirement_identity_matches(document: _RetirementDocument, name: str) -> bool:
    before, after = document.before, document.after
    if before.get("base_item"):
        return False
    if name != before.get("name", ""):
        return False
    if not _retirement_class_matches(before, after):
        return False
    before_metadata = before.get("metadata_id", "")
    after_metadata = after.get("metadata_id", "")
    if (
        before_metadata != after_metadata
        and LEGACY_METADATA_ALIASES.get(before_metadata) != after_metadata
    ):
        return False
    return before.get("rarity_id", "normal") == "normal"


def _removal_evidence(
    document: _RetirementDocument,
    page: Snapshot,
    history: ArticleTemplate,
    build_key: tuple[tuple[int, ...], str],
) -> tuple[str, str] | None:
    try:
        release_key = _version_key(document.released)
        removal_key = _version_key(document.removed)
    except ValueError:
        return None
    if not (release_key < removal_key <= build_key):
        return None
    notes = prepared_removals.get()
    note = (
        notes[page.text]
        if notes and page.text in notes
        else removal_note(history, document.removed, document.before.get("name", ""))
    )
    return (document.removed, note) if note else None


def _release_evidence(
    document: _RetirementDocument,
    history: ArticleTemplate,
    build: str,
    build_key: tuple[tuple[int, ...], str],
) -> tuple[str, str] | None:
    try:
        release_key = _version_key(document.released)
    except ValueError:
        return None
    if release_key > build_key:
        return None
    if not document.historical:
        return "", ""
    return _historical_removal(history, document.released, build, document.before.get("name", ""))


def _retirement_evidence(
    document: _RetirementDocument,
    page: Snapshot,
    history: ArticleTemplate,
    build: str,
    build_key: tuple[tuple[int, ...], str],
) -> tuple[str, str] | None:
    released, removed = document.released, document.removed
    if released and removed:
        return _removal_evidence(document, page, history, build_key)
    if released:
        return _release_evidence(document, history, build, build_key)
    return None if removed else ("", "")


def check_retired_item(source: Draft, page: Snapshot, build: str) -> Retirement | None:
    """Verify an explicitly retired article by identity, dates and availability.

    Historical pages are read-only. Current-client mechanics can legitimately
    drift after an item leaves the game, so they are not required to match;
    identity, release/removal interval, availability and dated history evidence
    are still validated.

    Returns:
        The computed value."""
    document = _retirement_document(source, page)
    if document is None:
        return None
    name = _retirement_name(document)
    if name is None or not _retirement_identity_matches(document, name):
        return None
    try:
        build_key = _version_key(build)
    except ValueError:
        return None
    evidence = _retirement_evidence(document, page, document.history, build, build_key)
    if evidence is None:
        return None
    reason_version, note = evidence
    if not note and not document.in_game_false:
        return None
    fields = _retirement_fields(document.before, document.after)
    if note:
        reason = (
            f"Matched metadata ID, name and class with {len(fields)} "
            f"fields. Version {reason_version} records “{note}”"
        )
    else:
        reason = (
            "Matched metadata ID, name and class; page explicitly marks the item unavailable"
            + (f" (release {document.released})" if document.released else "")
        )
    return Retirement(reason, fields)
