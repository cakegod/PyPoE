"""Read-only checks for retired bases still present in BaseItemTypes."""

import re
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol, cast, runtime_checkable

from mwparserfromhell.nodes import Tag, Text, Wikilink

from PyPoE.export.draft import Draft
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import ArticleTemplate, comparison_fields
from PyPoE.wiki.poe2.item_constants import LEGACY_METADATA_ALIASES
from PyPoE.wiki.release.tooltips import TOOLTIPS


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
        msg = f"Invalid version {version!r}"
        raise ValueError(msg)
    numbers = tuple(int(part) for part in match[1].split("."))
    if len(numbers) > _MAX_VERSION_PARTS:
        msg = f"Invalid version {version!r}"
        raise ValueError(msg)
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
    code = cast("_ArticleCode", cast("object", article.code))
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


def _node_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, Text):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return "".join(_node_text(node) for node in cast("Sequence[object]", value))
    if isinstance(value, Wikilink):
        return _node_text(value.text if value.text is not None else value.title)
    if isinstance(value, Tag):
        tag = cast("_TagNode", cast("object", value))
        if _hidden_tag(tag):
            return ""
        return _node_text(tag.contents)
    if isinstance(value, _Nodes):
        return "".join(_node_text(node) for node in value.nodes)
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


def check_retired_item(source: Draft, page: Snapshot, build: str) -> Retirement | None:
    """Verify an explicitly retired article by identity, dates and availability.

    Historical pages are read-only. Current-client mechanics can legitimately
    drift after an item leaves the game, so they are not required to match;
    identity, release/removal interval, availability and dated history evidence
    are still validated.

    Returns:
        The computed value."""
    try:
        before = comparison_fields(page.text)
        after = comparison_fields(source.text, generated=True)
        history = ArticleTemplate.read(page.text)
    except (ValueError, RecursionError):
        return None
    historical_text = re.sub(r"<!--.*?-->", "", page.text, flags=re.DOTALL)
    if _UNRELEASED_TEMPLATE.search(historical_text):
        return None
    historical = bool(_HISTORICAL_TEMPLATE.search(historical_text))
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
    name = before.get("name", "")
    after_name = after.get("name", "")
    name_matches = name == after_name
    if historical and released and removed and not name_matches:
        name_matches = after_name.startswith(name + " ") and bool(
            _ROMAN.fullmatch(after_name[len(name) + 1 :])
        )
    if not name_matches:
        return None
    if before.get("base_item"):
        return None
    if before.get("class_id") != after.get("class_id") and not (
        before.get("class_id") == "Shield"
        and after.get("class_id") in {"TowerShield", "CrestShield", "Targe"}
    ):
        return None
    before_metadata = before.get("metadata_id", "")
    after_metadata = after.get("metadata_id", "")
    if (
        before_metadata != after_metadata
        and LEGACY_METADATA_ALIASES.get(before_metadata) != after_metadata
    ):
        return None
    if before.get("rarity_id", "normal") != "normal":
        return None
    try:
        build_key = _version_key(build)
    except ValueError:
        return None

    note = ""
    reason_version = removed
    if released and removed:
        try:
            release_key = _version_key(released)
            removal_key = _version_key(removed)
        except ValueError:
            return None
        if not (release_key < removal_key <= build_key):
            return None
        notes = prepared_removals.get()
        note = (
            notes[page.text]
            if notes and page.text in notes
            else removal_note(history, removed, name)
        )
        if not note:
            return None
    elif released:
        try:
            release_key = _version_key(released)
        except ValueError:
            return None
        if release_key > build_key:
            return None
        if historical:
            evidence = _historical_removal(history, released, build, name)
            if not evidence:
                return None
            reason_version, note = evidence
    elif removed:
        return None

    if not note and not in_game_false:
        return None
    if note:
        reason = (
            f"Matched metadata ID, name and class with {len(_retirement_fields(before, after))} "
            f"fields. Version {reason_version} records “{note}”"
        )
    else:
        reason = (
            "Matched metadata ID, name and class; page explicitly marks the item unavailable"
            + (f" (release {released})" if released else "")
        )
    return Retirement(reason, _retirement_fields(before, after))
