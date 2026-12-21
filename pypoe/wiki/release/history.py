"""Read-only checks for retired bases still present in BaseItemTypes."""

import re
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol, cast, runtime_checkable
lazy from collections.abc import Callable, Iterator, Sequence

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


type _VersionKey = tuple[tuple[int, ...], str]


def _version_key(version: str) -> _VersionKey:
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+){1,})([a-z]?)", version)
    if not bool(match):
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


def _rows(article: ArticleTemplate) -> Iterator[_Row]:
    code = cast(
        "_ArticleCode", cast("object", article.code)
    )  # cast: narrow the parser recursive section API.
    sections = code.get_sections(
        matches=r"(?i)^\s*(?:version history|legacy variants)\s*$", levels=[2]
    )
    for section in sections:
        section_code = cast("_Section", section)
        for row in section_code.filter_templates(recursive=False):
            template = cast("_Row", row)
            if (
                template.name.matches("Version history table row")
                and template.has(1)
                and template.has(2)
            ):
                yield template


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
    if bool(re.search(r"(?:^|;)(?:display:none|visibility:hidden)(?:!important)?(?:;|$)", style)):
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
    return isinstance(node, Tag) and node.wiki_markup == "*"


def _lines(row: _Row) -> Iterator[str]:
    """Plain top-level bullet lines in an active history row.

    Yields:
        Normalized visible bullets in document order."""
    value = row.get(2).value
    if not isinstance(value, _Nodes):
        return
    nodes = value.nodes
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
        if bool(segment):
            yield " ".join(segment.splitlines()[0].split())
        index = end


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
    if not bool(name):
        return False
    cleaned = re.sub(r"[']s\b", "", line.casefold())
    words: list[str] = re.findall(r"[a-z0-9]+", cleaned)
    line_stems = [_stem(word) for word in words]
    name_text = re.sub(r"[']s\b", "", name.casefold())
    name_words: list[str] = re.findall(r"[a-z0-9]+", name_text)
    name_stems = [_stem(word) for word in name_words]
    if not bool(name_stems):
        return False
    width = len(name_stems)
    return any(
        line_stems[offset : offset + width] == name_stems
        for offset in range(len(line_stems) - width + 1)
    )


def _removal_line(line: str, name: str) -> str:
    if bool(bool(_EXACT_REMOVAL.fullmatch(line)) or _IMPLICIT_REMOVAL.match(line)):
        return line
    if bool(re.match(r"^(?:A|An) bug\b|^Fixed\b", line, re.IGNORECASE)):
        return ""
    if not bool(_REMOVAL.search(line)):
        return ""
    if _mentions_item(line, name):
        return line
    if bool(re.match(r"^(?:The|This) item\b", line, re.IGNORECASE)):
        return line
    return ""


def _find_removal(
    article: ArticleTemplate, name: str, eligible: Callable[[str], bool]
) -> tuple[str, str] | None:
    evidence: tuple[str, str] | None = None
    for row in _rows(article):
        version = str(row.get(1).value).strip()
        selected = evidence is None and eligible(version)
        for line in _lines(row):
            # A later reintroduction invalidates even a matching removal date.
            if _reintroduced(line):
                return None
            if bool(selected and (note := _removal_line(line, name))):
                evidence = version, note
                selected = False
    return evidence


def removal_note(article: ArticleTemplate, version: str, name: str = "") -> str:
    """Require a dated, active statement. A disabled flag alone is insufficient.

    Returns:
        The removal text, or an empty string when unconfirmed."""
    evidence = _find_removal(article, name, lambda candidate: candidate == version)
    return evidence[1] if bool(evidence) else ""


def _historical_removal(
    article: ArticleTemplate, release: _VersionKey, build: _VersionKey, name: str
) -> tuple[str, str] | None:
    """Find dated removal evidence for a historical-template page without removal_version.

    Returns:
        The matching version and text, or None when unconfirmed."""

    def in_window(version: str) -> bool:
        return bool(_VERSION.fullmatch(version)) and release < _version_key(version) <= build

    return _find_removal(article, name, in_window)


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
    if (bool(bool(released) and not bool(_VERSION.fullmatch(released)))) or (
        bool(removed) and not bool(_VERSION.fullmatch(removed))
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
    if historical and not (bool(bool(released) or removed)):
        return None
    if not bool(before.get("name")):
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
    if bool(_UNRELEASED_TEMPLATE.search(historical_text)):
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
    if (
        document.historical
        and bool(document.released)
        and bool(document.removed)
        and not name_matches
    ):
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
    if bool(before.get("base_item")):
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
    build_key: _VersionKey,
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
        if (bool(notes) and page.text in notes)
        else removal_note(document.history, document.removed, document.before.get("name", ""))
    )
    return (document.removed, note) if bool(note) else None


def _release_evidence(
    document: _RetirementDocument,
    build_key: _VersionKey,
) -> tuple[str, str] | None:
    try:
        release_key = _version_key(document.released)
    except ValueError:
        return None
    if release_key > build_key:
        return None
    if not document.historical:
        return "", ""
    return _historical_removal(
        document.history, release_key, build_key, document.before.get("name", "")
    )


def _retirement_evidence(
    document: _RetirementDocument,
    page: Snapshot,
    build_key: _VersionKey,
) -> tuple[str, str] | None:
    released, removed = document.released, document.removed
    if bool(bool(released) and removed):
        return _removal_evidence(document, page, build_key)
    if bool(released):
        return _release_evidence(document, build_key)
    return None if bool(removed) else ("", "")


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
    evidence = _retirement_evidence(document, page, build_key)
    if evidence is None:
        return None
    reason_version, note = evidence
    if not bool(note) and not document.in_game_false:
        return None
    fields = _retirement_fields(document.before, document.after)
    if bool(note):
        reason = (
            f"Matched metadata ID, name and class with {len(fields)} "
            f"fields. Version {reason_version} records “{note}”"
        )
    else:
        reason = (
            "Matched metadata ID, name and class; page explicitly marks the item unavailable"
            + (f" (release {document.released})" if bool(document.released) else "")
        )
    return Retirement(reason, fields)
